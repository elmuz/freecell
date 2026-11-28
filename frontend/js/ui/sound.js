/**
 * Tiny synthesised sound effects. No audio files, no network, no build step.
 * The AudioContext is created on the first user gesture so browser autoplay
 * policies never block the game.
 */

export class Sound {
  constructor(getSettings) {
    this.getSettings = getSettings;
    this.ctx = null;
    this.unlocked = false;
    const unlock = () => {
      this.unlocked = true;
      globalThis.removeEventListener('pointerdown', unlock);
      globalThis.removeEventListener('keydown', unlock);
    };
    globalThis.addEventListener?.('pointerdown', unlock, { once: true });
    globalThis.addEventListener?.('keydown', unlock, { once: true });
  }

  enabled() {
    return Boolean(this.getSettings()?.sounds);
  }

  context() {
    // Browsers refuse to start audio before a user gesture; stay silent until
    // the player has interacted instead of logging a warning on every deal.
    if (!this.enabled() || !this.unlocked) return null;
    if (!this.ctx) {
      const Ctx = globalThis.AudioContext || globalThis.webkitAudioContext;
      if (!Ctx) return null;
      this.ctx = new Ctx();
    }
    if (this.ctx.state === 'suspended') this.ctx.resume();
    return this.ctx;
  }

  tone(freq, duration, { type = 'sine', gain = 0.05, delay = 0 } = {}) {
    const ctx = this.context();
    if (!ctx) return;
    const start = ctx.currentTime + delay;
    const osc = ctx.createOscillator();
    const amp = ctx.createGain();
    osc.type = type;
    osc.frequency.setValueAtTime(freq, start);
    amp.gain.setValueAtTime(0.0001, start);
    amp.gain.exponentialRampToValueAtTime(gain, start + 0.01);
    amp.gain.exponentialRampToValueAtTime(0.0001, start + duration);
    osc.connect(amp).connect(ctx.destination);
    osc.start(start);
    osc.stop(start + duration + 0.02);
  }

  play(name) {
    switch (name) {
      case 'place':
        this.tone(620, 0.06, { type: 'triangle', gain: 0.04 });
        break;
      case 'foundation':
        this.tone(760, 0.07, { type: 'triangle', gain: 0.04 });
        this.tone(1040, 0.08, { type: 'triangle', gain: 0.03, delay: 0.05 });
        break;
      case 'invalid':
        this.tone(180, 0.14, { type: 'sawtooth', gain: 0.03 });
        break;
      case 'deal':
        this.tone(420, 0.05, { type: 'triangle', gain: 0.025 });
        this.tone(520, 0.05, { type: 'triangle', gain: 0.025, delay: 0.07 });
        break;
      case 'win':
        [523, 659, 784, 1047].forEach((freq, i) => {
          this.tone(freq, 0.28, { type: 'triangle', gain: 0.05, delay: i * 0.12 });
        });
        break;
      default:
        break;
    }
  }
}
