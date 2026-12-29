//! Voice input: Desktop records the microphone itself (cpal), only while the mic button is on, and
//! hands the recording to its own engine (POST /api/transcribe). The engine turns it into text on this
//! computer by default (whisper.cpp, free, nothing leaves the computer), or through the person's AI
//! provider if they chose that in Settings. The recording lives in memory only and is dropped after.
//! The page never touches the microphone or the audio: it gets back only the words.

use cpal::traits::{DeviceTrait, HostTrait, StreamTrait};
use serde_json::{json, Value};
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};

pub const RATE: u32 = 16_000;
pub const MAX_SECS: u64 = 300;

struct Recording {
    stop: Arc<AtomicBool>,
    handle: std::thread::JoinHandle<Result<(Vec<f32>, u32), String>>,
}

static REC: Mutex<Option<Recording>> = Mutex::new(None);

pub fn recording() -> bool {
    REC.lock().unwrap().is_some()
}

/// Start listening. The stream lives on its own thread (an audio stream can't move between threads on
/// every system) and stops by itself after MAX_SECS.
pub fn start() -> Result<(), String> {
    let mut rec = REC.lock().unwrap();
    if rec.is_some() {
        return Ok(());
    }
    let stop = Arc::new(AtomicBool::new(false));
    let (ready_tx, ready_rx) = std::sync::mpsc::channel::<Result<(), String>>();
    let flag = stop.clone();
    let handle = std::thread::spawn(move || {
        let fail = |m: String, tx: &std::sync::mpsc::Sender<Result<(), String>>| {
            let _ = tx.send(Err(m.clone()));
            Err(m)
        };
        let host = cpal::default_host();
        let Some(dev) = host.default_input_device() else {
            return fail("Bubs can't find a microphone. Plug one in, or check the sound settings.".into(), &ready_tx);
        };
        let cfg = match dev.default_input_config() {
            Ok(c) => c,
            Err(e) => return fail(format!("The microphone can't be opened ({e})."), &ready_tx),
        };
        let rate = cfg.sample_rate();
        let ch = cfg.channels().max(1) as usize;
        let buf: Arc<Mutex<Vec<f32>>> = Arc::new(Mutex::new(Vec::new()));
        let cap = (MAX_SECS as usize + 1) * rate as usize;
        let err = |e: cpal::Error| log::warn!("microphone: {e}");
        macro_rules! stream {
            ($t:ty, $conv:expr) => {{
                let b = buf.clone();
                dev.build_input_stream(cfg.clone().into(), move |data: &[$t], _: &_| {
                    let mut b = b.lock().unwrap();
                    if b.len() < cap {
                        b.extend(data.chunks(ch).map(|f| f.iter().map(|&s| $conv(s)).sum::<f32>() / ch as f32));
                    }
                }, err, None)
            }};
        }
        let made = match cfg.sample_format() {
            cpal::SampleFormat::F32 => stream!(f32, |s: f32| s),
            cpal::SampleFormat::I16 => stream!(i16, |s: i16| s as f32 / 32768.0),
            cpal::SampleFormat::I32 => stream!(i32, |s: i32| s as f32 / 2147483648.0),
            cpal::SampleFormat::U16 => stream!(u16, |s: u16| (s as f32 - 32768.0) / 32768.0),
            f => return fail(format!("The microphone sends sound in a form Bubs can't read ({f})."), &ready_tx),
        };
        let stream = match made {
            Ok(s) => s,
            Err(e) => return fail(format!("The microphone can't be opened ({e})."), &ready_tx),
        };
        if let Err(e) = stream.play() {
            return fail(format!("The microphone didn't start ({e})."), &ready_tx);
        }
        let _ = ready_tx.send(Ok(()));
        let t0 = Instant::now();
        while !flag.load(Ordering::Relaxed) && t0.elapsed() < Duration::from_secs(MAX_SECS) {
            std::thread::sleep(Duration::from_millis(40));
        }
        drop(stream);
        let samples = std::mem::take(&mut *buf.lock().unwrap());
        Ok((samples, rate))
    });
    match ready_rx.recv_timeout(Duration::from_secs(5)) {
        Ok(Ok(())) => {
            *rec = Some(Recording { stop, handle });
            Ok(())
        }
        Ok(Err(m)) => Err(m),
        Err(_) => {
            stop.store(true, Ordering::Relaxed);
            Err("The microphone didn't answer. Check that no other app holds it.".into())
        }
    }
}

/// Stop listening and give back the recording as 16 kHz 16-bit mono WAV, or None if nothing was on.
pub fn stop() -> Result<Option<Vec<u8>>, String> {
    let Some(rec) = REC.lock().unwrap().take() else { return Ok(None) };
    rec.stop.store(true, Ordering::Relaxed);
    let (samples, rate) = rec.handle.join().map_err(|_| "The recording stopped unexpectedly.".to_string())??;
    Ok(Some(wav16(&resample(&samples, rate, RATE))))
}

/// Drop a recording without using it.
pub fn cancel() {
    if let Some(rec) = REC.lock().unwrap().take() {
        rec.stop.store(true, Ordering::Relaxed);
        let _ = rec.handle.join();
    }
}

/// Linear resampling: plenty for speech, which is all this is for.
pub fn resample(x: &[f32], from: u32, to: u32) -> Vec<f32> {
    if from == to || x.is_empty() {
        return x.to_vec();
    }
    let n = (x.len() as u64 * to as u64 / from as u64) as usize;
    let step = from as f64 / to as f64;
    (0..n).map(|i| {
        let p = i as f64 * step;
        let j = p as usize;
        let f = (p - j as f64) as f32;
        let a = x[j.min(x.len() - 1)];
        let b = x[(j + 1).min(x.len() - 1)];
        a + (b - a) * f
    }).collect()
}

pub fn wav16(x: &[f32]) -> Vec<u8> {
    let data_len = (x.len() * 2) as u32;
    let mut out = Vec::with_capacity(44 + data_len as usize);
    out.extend_from_slice(b"RIFF");
    out.extend_from_slice(&(36 + data_len).to_le_bytes());
    out.extend_from_slice(b"WAVEfmt ");
    out.extend_from_slice(&16u32.to_le_bytes());
    out.extend_from_slice(&1u16.to_le_bytes()); // PCM
    out.extend_from_slice(&1u16.to_le_bytes()); // mono
    out.extend_from_slice(&RATE.to_le_bytes());
    out.extend_from_slice(&(RATE * 2).to_le_bytes());
    out.extend_from_slice(&2u16.to_le_bytes());
    out.extend_from_slice(&16u16.to_le_bytes());
    out.extend_from_slice(b"data");
    out.extend_from_slice(&data_len.to_le_bytes());
    for s in x {
        out.extend_from_slice(&((s.clamp(-1.0, 1.0) * 32767.0) as i16).to_le_bytes());
    }
    out
}

pub fn base64(data: &[u8]) -> String {
    const T: &[u8; 64] = b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    let mut s = String::with_capacity(data.len().div_ceil(3) * 4);
    for c in data.chunks(3) {
        let n = (c[0] as u32) << 16 | (*c.get(1).unwrap_or(&0) as u32) << 8 | *c.get(2).unwrap_or(&0) as u32;
        s.push(T[(n >> 18) as usize & 63] as char);
        s.push(T[(n >> 12) as usize & 63] as char);
        s.push(if c.len() > 1 { T[(n >> 6) as usize & 63] as char } else { '=' });
        s.push(if c.len() > 2 { T[n as usize & 63] as char } else { '=' });
    }
    s
}

/// What the mic button needs: the chosen way, whether the speech model is here, the download's progress.
pub fn slim_status(v: &Value) -> Value {
    let l = &v["local"];
    json!({
        "mode": if v["mode"] == "provider" { "provider" } else { "local" },
        "local": {
            "available": l["available"].as_bool().unwrap_or(false),
            "model_ready": l["model_ready"].as_bool().unwrap_or(false),
            "model_mb": l["model_mb"].as_u64().unwrap_or(0),
            "downloading": l["downloading"].as_bool().unwrap_or(false),
            "progress": l["progress"].as_f64(),
            "error": l["error"].as_str().map(|e| crate::backend::clip(e, 300)),
        },
        "provider": {
            "name": if v["provider"]["name"] == "gemini" { "gemini" } else { "openai" },
            "key": v["provider"]["key"].as_bool().unwrap_or(false),
        },
        "recording": recording(),
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn wav_header_and_length() {
        let w = wav16(&[0.0, 1.0, -1.0, 0.5]);
        assert_eq!(&w[0..4], b"RIFF");
        assert_eq!(&w[8..16], b"WAVEfmt ");
        assert_eq!(u32::from_le_bytes(w[24..28].try_into().unwrap()), 16_000);
        assert_eq!(w.len(), 44 + 8);
        assert_eq!(i16::from_le_bytes([w[46], w[47]]), 32767);
        assert_eq!(i16::from_le_bytes([w[48], w[49]]), -32767);
    }

    #[test]
    fn resample_keeps_length_in_proportion() {
        let x: Vec<f32> = (0..48_000).map(|i| (i as f32 / 100.0).sin()).collect();
        assert_eq!(resample(&x, 48_000, 16_000).len(), 16_000);
        assert_eq!(resample(&x, 16_000, 16_000).len(), 48_000);
        assert!(resample(&[], 44_100, 16_000).is_empty());
    }

    #[test]
    fn base64_matches_the_standard() {
        assert_eq!(base64(b""), "");
        assert_eq!(base64(b"f"), "Zg==");
        assert_eq!(base64(b"fo"), "Zm8=");
        assert_eq!(base64(b"foo"), "Zm9v");
        assert_eq!(base64(b"foobar"), "Zm9vYmFy");
    }

    #[test]
    fn status_is_slim() {
        let v = json!({"mode": "provider", "local": {"available": true, "model_ready": false, "model_mb": 82,
            "downloading": true, "progress": 0.5, "error": null}, "provider": {"name": "gemini", "key": true, "x": "sk-1"}});
        let s = slim_status(&v);
        assert_eq!(s["mode"], "provider");
        assert_eq!(s["provider"]["name"], "gemini");
        assert!(s["provider"].get("x").is_none());
        assert_eq!(s["local"]["progress"], 0.5);
    }
}
