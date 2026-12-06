//! LED dimming and the startup animation.
//!
//! The 595s can only switch each LED channel on or off, so brightness is done in software: the
//! firmware sends a new LED frame on every chain transfer (back to back, so several kHz), and
//! [`Dimmer`] decides per frame whether each LED is on. It uses first-order sigma-delta
//! modulation rather than plain PWM, which spreads the on-frames as evenly as possible and so
//! flickers least at a given frame rate.

use crate::MAX_PEDALS;
use crate::config::{Config, MAX_BRIGHTNESS};

/// What one module's LED should show: 595 colour bits and a perceptual level, 0–255.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub struct Light {
    pub bits: u8,
    pub level: u8,
}

impl Light {
    pub const OFF: Light = Light { bits: 0, level: 0 };

    /// `bits` at a brightness in percent (0–[`MAX_BRIGHTNESS`]).
    pub fn new(bits: u8, brightness: u8) -> Self {
        Light { bits, level: percent_to_level(brightness) }
    }
}

pub fn percent_to_level(percent: u8) -> u8 {
    (percent.min(MAX_BRIGHTNESS) as u32 * 255 / MAX_BRIGHTNESS as u32) as u8
}

/// Duty cycle out of [`FULL_DUTY`] for a perceptual level, with a gamma of 2.
///
/// Any nonzero level gets at least [`MIN_DUTY`]: below that, the on-frames are so far apart
/// that the LED visibly flickers instead of looking dim.
pub fn duty(level: u8) -> u32 {
    match level {
        0 => 0,
        255 => FULL_DUTY,
        l => (l as u32 * l as u32).max(MIN_DUTY),
    }
}

pub const FULL_DUTY: u32 = 1 << 16;
/// 1/128. With 4 modules a frame takes about 80 µs, so this is still a ~100 Hz pulse train.
pub const MIN_DUTY: u32 = FULL_DUTY / 128;

pub struct Dimmer {
    acc: [u32; MAX_PEDALS],
}

impl Default for Dimmer {
    fn default() -> Self {
        Self::new()
    }
}

impl Dimmer {
    pub const fn new() -> Self {
        Dimmer { acc: [0; MAX_PEDALS] }
    }

    /// The 595 bits to send for the next frame.
    pub fn frame(&mut self, lights: &[Light; MAX_PEDALS]) -> [u8; MAX_PEDALS] {
        core::array::from_fn(|i| {
            let acc = &mut self.acc[i];
            *acc += duty(lights[i].level);
            if *acc >= FULL_DUTY {
                *acc -= FULL_DUTY;
                lights[i].bits
            } else {
                0
            }
        })
    }
}

/// Every LED shows white at its brightness for this long, ...
const WHITE_HOLD_US: u64 = 150_000;
/// ... then fades out over this long.
const WHITE_FADE_US: u64 = 450_000;
/// Then each module lights in its colour, this long after the one before it, ...
const SWEEP_STEP_US: u64 = 60_000;
/// ... rising over this long ...
const SWEEP_RISE_US: u64 = 40_000;
/// ... and fading out over this long.
const SWEEP_FALL_US: u64 = 300_000;
const SWEEP_START_US: u64 = WHITE_HOLD_US + WHITE_FADE_US;

/// The startup animation's LEDs `t_us` after it started, or `None` once it is over.
///
/// Uses each pedal's colour and brightness from `config`, and sweeps over `connected` modules.
pub fn startup(t_us: u64, config: &Config, connected: usize) -> Option<[Light; MAX_PEDALS]> {
    let connected = connected.clamp(1, MAX_PEDALS);
    let end =
        SWEEP_START_US + (connected as u64 - 1) * SWEEP_STEP_US + SWEEP_RISE_US + SWEEP_FALL_US;
    if t_us >= end {
        return None;
    }
    Some(core::array::from_fn(|i| {
        let p = &config.pedals[i];
        let (bits, envelope) = if t_us < SWEEP_START_US {
            (0b111, ramp_down(t_us.saturating_sub(WHITE_HOLD_US), WHITE_FADE_US))
        } else {
            let t = (t_us - SWEEP_START_US).checked_sub(i as u64 * SWEEP_STEP_US);
            let envelope = match t {
                None => 0,
                Some(t) if t < SWEEP_RISE_US => 255 - ramp_down(t, SWEEP_RISE_US),
                Some(t) => ramp_down(t - SWEEP_RISE_US, SWEEP_FALL_US),
            };
            (p.color.bits(), envelope)
        };
        let level = percent_to_level(p.brightness) as u32 * envelope as u32 / 255;
        Light { bits, level: level as u8 }
    }))
}

/// 255 at `t` = 0, falling linearly to 0 at `t` = `len`.
fn ramp_down(t: u64, len: u64) -> u8 {
    (255 - (t.min(len) * 255 / len)) as u8
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::config::Color;

    fn on_frames(level: u8, frames: usize) -> usize {
        let mut d = Dimmer::new();
        let mut lights = [Light::OFF; MAX_PEDALS];
        lights[0] = Light { bits: 0b001, level };
        (0..frames).filter(|_| d.frame(&lights)[0] == 0b001).count()
    }

    #[test]
    fn dimmer_duty() {
        assert_eq!(on_frames(0, 1000), 0);
        assert_eq!(on_frames(255, 1000), 1000);
        // Level 128: duty 128² / 65536 = 1/4.
        assert_eq!(on_frames(128, 4000), 1000);
        // The floor.
        assert_eq!(on_frames(1, 1280), 10);
    }

    #[test]
    fn dimmer_spreads_on_frames() {
        let mut d = Dimmer::new();
        let mut lights = [Light::OFF; MAX_PEDALS];
        lights[0] = Light { bits: 0b111, level: 128 };
        let on: std::vec::Vec<bool> = (0..16).map(|_| d.frame(&lights)[0] != 0).collect();
        for w in on.windows(4) {
            assert_eq!(w.iter().filter(|&&b| b).count(), 1);
        }
    }

    #[test]
    fn percent_levels() {
        assert_eq!(percent_to_level(0), 0);
        assert_eq!(percent_to_level(100), 255);
        assert_eq!(percent_to_level(50), 127);
    }

    #[test]
    fn startup_sequence() {
        let mut cfg = Config::default();
        cfg.pedals[1].color = Color::Blue;
        cfg.pedals[2].brightness = 50;

        let at = |t| startup(t, &cfg, 3).unwrap();
        // White at each pedal's brightness, then fading.
        assert_eq!(at(0)[0], Light { bits: 0b111, level: 255 });
        assert_eq!(at(0)[2], Light { bits: 0b111, level: 127 });
        assert!(at(WHITE_HOLD_US + WHITE_FADE_US / 2)[0].level < 255);
        // The sweep reaches pedal 1 one step after pedal 0, in pedal 1's colour.
        let peak0 = SWEEP_START_US + SWEEP_RISE_US;
        assert_eq!(at(peak0)[0], Light { bits: Color::Red.bits(), level: 255 });
        assert_eq!(at(peak0)[1].level, 0);
        assert_eq!(at(peak0 + SWEEP_STEP_US)[1], Light { bits: Color::Blue.bits(), level: 255 });

        let end = SWEEP_START_US + 2 * SWEEP_STEP_US + SWEEP_RISE_US + SWEEP_FALL_US;
        assert!(startup(end - 1, &cfg, 3).is_some());
        assert_eq!(startup(end, &cfg, 3), None);
        // More modules, longer sweep.
        assert!(startup(end, &cfg, 4).is_some());
    }
}
