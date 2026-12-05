/** A small dance groove made with WebAudio (no files, no licences): four-on-the-floor kick, claps on 2 and 4,
 * off-beat hats, a bass line and chord stabs over Am-F-C-G. `clock()` says where the beat is, as heard, so the
 * avatar dances on the music (motion.js `dance({ clock })`). */

const PROGRESSION = [  // one chord a bar: [bass root, chord] in MIDI notes
  [45, [57, 60, 64]],  // Am
  [41, [57, 60, 65]],  // F
  [48, [55, 60, 64]],  // C
  [43, [55, 59, 62]],  // G
] as const;
const BASS = [0, 0, 12, 0, 0, 12, 0, 7];  // eighths of a bar, semitones above the root

const hz = (midi: number) => 440 * 2 ** ((midi - 69) / 12);

export class Groove {
  readonly bpm: number;
  private readonly ctx: AudioContext;
  private out: GainNode | null = null;
  private noise: AudioBuffer | null = null;
  private timer = 0;
  private t0 = 0;       // audio time of beat 0
  private next = 0;     // the next eighth to schedule
  private on = false;

  constructor(ctx: AudioContext, bpm = 118) {
    this.ctx = ctx;
    this.bpm = bpm;
  }

  get playing(): boolean {
    return this.on;
  }

  /** ms since beat 0 as heard now (the output latency taken off); negative before the first beat */
  clock = (): number => {
    const heard = this.ctx.currentTime - (this.ctx.outputLatency || 0) - (this.ctx.baseLatency || 0);
    return (heard - this.t0) * 1000;
  };

  async start(): Promise<void> {
    if (this.on) return;
    await this.ctx.resume();
    this.on = true;
    const comp = this.ctx.createDynamicsCompressor();
    this.out = this.ctx.createGain();
    this.out.gain.value = 0.55;
    this.out.connect(comp).connect(this.ctx.destination);
    if (!this.noise) {
      const n = this.ctx.createBuffer(1, this.ctx.sampleRate, this.ctx.sampleRate);
      const d = n.getChannelData(0);
      for (let i = 0; i < d.length; i++) d[i] = Math.random() * 2 - 1;
      this.noise = n;
    }
    this.t0 = this.ctx.currentTime + 0.1;
    this.next = 0;
    this.schedule();
    this.timer = window.setInterval(() => this.schedule(), 25);
  }

  stop(): void {
    if (!this.on) return;
    this.on = false;
    window.clearInterval(this.timer);
    const out = this.out;
    this.out = null;
    if (out) {
      out.gain.setTargetAtTime(0, this.ctx.currentTime, 0.05);
      window.setTimeout(() => out.disconnect(), 400);
    }
  }

  private get eighth(): number {
    return 30 / this.bpm;
  }

  // everything due in the next 150 ms
  private schedule(): void {
    while (this.on && this.t0 + this.next * this.eighth < this.ctx.currentTime + 0.15) {
      this.play(this.next, this.t0 + this.next * this.eighth);
      this.next++;
    }
  }

  private play(n: number, t: number): void {
    const inBar = n % 8, bar = Math.floor(n / 8);
    const [root, chord] = PROGRESSION[bar % PROGRESSION.length]!;
    if (inBar % 2 === 0) this.kick(t);
    if (inBar === 2 || inBar === 6) this.clap(t);
    if (inBar % 2 === 1) this.hat(t, 0.09);
    this.bass(hz(root + BASS[inBar]!), t);
    if (inBar === 3 || inBar === 7) for (const m of chord) this.stab(hz(m), t);
  }

  private env(t: number, peak: number, decay: number): GainNode {
    const g = this.ctx.createGain();
    g.gain.setValueAtTime(0.0001, t);
    g.gain.exponentialRampToValueAtTime(peak, t + 0.005);
    g.gain.exponentialRampToValueAtTime(0.0001, t + decay);
    g.connect(this.out!);
    return g;
  }

  private kick(t: number): void {
    const o = this.ctx.createOscillator();
    o.frequency.setValueAtTime(150, t);
    o.frequency.exponentialRampToValueAtTime(45, t + 0.12);
    o.connect(this.env(t, 1, 0.35));
    o.start(t);
    o.stop(t + 0.4);
  }

  private burst(t: number, type: BiquadFilterType, freq: number, peak: number, decay: number): void {
    const s = this.ctx.createBufferSource();
    s.buffer = this.noise;
    const f = this.ctx.createBiquadFilter();
    f.type = type;
    f.frequency.value = freq;
    s.connect(f).connect(this.env(t, peak, decay));
    s.start(t);
    s.stop(t + decay + 0.05);
  }

  private clap(t: number): void {
    this.burst(t, "bandpass", 1500, 0.5, 0.18);
  }

  private hat(t: number, decay: number): void {
    this.burst(t, "highpass", 7000, 0.18, decay);
  }

  private bass(f: number, t: number): void {
    const o = this.ctx.createOscillator();
    o.type = "sawtooth";
    o.frequency.value = f;
    const lp = this.ctx.createBiquadFilter();
    lp.type = "lowpass";
    lp.frequency.setValueAtTime(900, t);
    lp.frequency.exponentialRampToValueAtTime(200, t + 0.2);
    o.connect(lp).connect(this.env(t, 0.32, 0.22));
    o.start(t);
    o.stop(t + 0.25);
  }

  private stab(f: number, t: number): void {
    const o = this.ctx.createOscillator();
    o.type = "square";
    o.frequency.value = f;
    const lp = this.ctx.createBiquadFilter();
    lp.type = "lowpass";
    lp.frequency.value = 2400;
    o.connect(lp).connect(this.env(t, 0.06, 0.18));
    o.start(t);
    o.stop(t + 0.2);
  }
}
