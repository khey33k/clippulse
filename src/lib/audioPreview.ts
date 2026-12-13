import { MusicPreset } from "@/types/clip";

let activeCtx: AudioContext | null = null;
let stopTimer: number | null = null;
let activeOnEnded: (() => void) | null = null;

export function stopMusicPreview(): void {
  if (stopTimer !== null) {
    window.clearTimeout(stopTimer);
    stopTimer = null;
  }
  if (activeCtx) {
    activeCtx.close().catch(() => {});
    activeCtx = null;
  }
  if (activeOnEnded) {
    const cb = activeOnEnded;
    activeOnEnded = null;
    cb();
  }
}

/**
 * Generates a crisp, attention-grabbing 5-second Web Audio preview
 * tailored to each TikTok music vibe (works offline on Desktop & iPhone Safari).
 */
export function playMusicPreview(
  preset: MusicPreset,
  volume = 0.28,
  onEnded?: () => void
): void {
  stopMusicPreview();
  if (preset === "none") {
    onEnded?.();
    return;
  }

  const AudioCtx =
    window.AudioContext ||
    // @ts-expect-error Safari legacy prefix
    window.webkitAudioContext;
  if (!AudioCtx) {
    onEnded?.();
    return;
  }

  const ctx = new AudioCtx();
  ctx.resume().catch(() => {});
  activeCtx = ctx;
  activeOnEnded = onEnded ?? null;
  const master = ctx.createGain();
  master.gain.value = Math.min(0.45, Math.max(0.08, volume * 1.1));
  master.connect(ctx.destination);

  const now = ctx.currentTime + 0.03;
  const durationSec = 5.2;

  const profiles: Record<
    Exclude<MusicPreset, "none">,
    { bpm: number; notes: number[]; wave: OscillatorType; bass: number; punch: boolean }
  > = {
    auto_ai: { bpm: 124, notes: [220, 261.63, 329.63, 392, 329.63, 293.66], wave: "triangle", bass: 55, punch: true },
    phonk_drive: { bpm: 132, notes: [146.83, 174.61, 164.81, 146.83, 220, 174.61], wave: "sawtooth", bass: 46.25, punch: true },
    suspense_story: { bpm: 96, notes: [110, 116.54, 130.81, 116.54, 98, 110], wave: "sine", bass: 55, punch: false },
    luxury_trap: { bpm: 118, notes: [196, 233.08, 293.66, 261.63, 233.08, 196], wave: "triangle", bass: 49, punch: true },
    hype_electro: { bpm: 128, notes: [261.63, 329.63, 392, 523.25, 392, 329.63], wave: "square", bass: 65.41, punch: true },
    lofi_podcast: { bpm: 88, notes: [174.61, 220, 261.63, 246.94, 220, 196], wave: "sine", bass: 65.41, punch: false },
  };

  const profile = profiles[preset] ?? profiles.auto_ai;
  const stepSec = 60 / profile.bpm / 2; // eighth notes
  const totalSteps = Math.floor(durationSec / stepSec);

  for (let i = 0; i < totalSteps; i++) {
    const t = now + i * stepSec;

    // Kick drum on downbeats for viral retention energy
    if (profile.punch && i % 4 === 0) {
      const kickOsc = ctx.createOscillator();
      const kickGain = ctx.createGain();
      kickOsc.type = "sine";
      kickOsc.frequency.setValueAtTime(135, t);
      kickOsc.frequency.exponentialRampToValueAtTime(38, t + 0.12);
      kickGain.gain.setValueAtTime(0.65, t);
      kickGain.gain.exponentialRampToValueAtTime(0.001, t + 0.16);
      kickOsc.connect(kickGain);
      kickGain.connect(master);
      kickOsc.start(t);
      kickOsc.stop(t + 0.18);
    }

    // Subtle sub-bass pulse
    if (i % 4 === 0 || (profile.punch && i % 4 === 2)) {
      const subOsc = ctx.createOscillator();
      const subGain = ctx.createGain();
      subOsc.type = "sine";
      subOsc.frequency.setValueAtTime(profile.bass, t);
      subGain.gain.setValueAtTime(0.24, t);
      subGain.gain.exponentialRampToValueAtTime(0.001, t + stepSec * 1.8);
      subOsc.connect(subGain);
      subGain.connect(master);
      subOsc.start(t);
      subOsc.stop(t + stepSec * 1.9);
    }

    // Hook melodic motif through warm low-pass filter
    if (i % 2 === 0 || preset === "hype_electro") {
      const osc = ctx.createOscillator();
      const filter = ctx.createBiquadFilter();
      const gain = ctx.createGain();
      osc.type = profile.wave;
      osc.frequency.setValueAtTime(profile.notes[i % profile.notes.length], t);
      filter.type = "lowpass";
      filter.frequency.setValueAtTime(preset === "phonk_drive" ? 1100 : 1800, t);

      gain.gain.setValueAtTime(0.001, t);
      gain.gain.linearRampToValueAtTime(0.18, t + 0.02);
      gain.gain.exponentialRampToValueAtTime(0.001, t + stepSec * 1.6);

      osc.connect(filter);
      filter.connect(gain);
      gain.connect(master);
      osc.start(t);
      osc.stop(t + stepSec * 1.7);
    }
  }

  // Smooth fade out at end
  master.gain.setValueAtTime(master.gain.value, now + durationSec - 0.5);
  master.gain.linearRampToValueAtTime(0.001, now + durationSec);

  stopTimer = window.setTimeout(() => {
    stopMusicPreview();
  }, durationSec * 1000);
}
