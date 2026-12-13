// Stranica radi i bez ovoga; skripta dodaje zvuk, titranje žica i živi prosjek.
(() => {
  const OPEN_STRINGS = [329.63, 246.94, 196, 146.83, 110, 82.41]; // E4 B3 G3 D3 A2 E2
  const calm = matchMedia('(prefers-reduced-motion: reduce)');
  let audio;
  let soundOn = true;
  try { soundOn = localStorage.getItem('riffrate-zvuk') !== '0'; } catch { /* privatni način */ }

  function startAudio() {
    audio ??= new (window.AudioContext || window.webkitAudioContext)();
    audio.resume();
    return audio;
  }

  // Karplus-Strong: kratak šum koji kruži kroz filtar zvuči kao trznuta žica.
  function pluckSound(string, fret) {
    if (!soundOn || !(window.AudioContext || window.webkitAudioContext)) return;
    startAudio();
    const rate = audio.sampleRate;
    const period = Math.round(rate / (OPEN_STRINGS[string] * 2 ** (fret / 12)));
    const buffer = audio.createBuffer(1, rate * 1.6, rate);
    const out = buffer.getChannelData(0);
    for (let i = 0; i < out.length; i++) {
      out[i] = i < period
        ? Math.random() * 2 - 1
        : 0.498 * (out[i - period] + out[Math.max(0, i - period - 1)]);
    }
    const source = audio.createBufferSource();
    const gain = audio.createGain();
    gain.gain.setValueAtTime(0.25, audio.currentTime);
    gain.gain.linearRampToValueAtTime(0, audio.currentTime + 1.6);
    source.buffer = buffer;
    source.connect(gain).connect(audio.destination);
    source.start();
  }

  function vibrate(button) {
    if (calm.matches) return;
    const path = button.querySelector('path');
    const start = performance.now();
    button.vibration = start;
    requestAnimationFrame(function frame(time) {
      if (button.vibration !== start) return; // novi trzaj je preuzeo žicu
      const t = Math.max(0, time - start) / 1000;
      const bend = 22 * Math.exp(-4 * t) * Math.cos(t * 70);
      path.setAttribute('d', t > 1.4 ? 'M0 20H1000' : `M0 20Q500 ${20 + bend} 1000 20`);
      if (t <= 1.4) requestAnimationFrame(frame);
    });
  }

  document.querySelectorAll('[data-pluck]').forEach((button) => {
    button.addEventListener('click', () => {
      pluckSound(Number(button.dataset.pluck), Math.round(button.dataset.score));
      vibrate(button);
    });
  });

  const toggle = document.querySelector('[data-sound]');
  if (toggle) {
    const show = () => { toggle.textContent = soundOn ? 'Isključi zvuk' : 'Uključi zvuk'; };
    toggle.hidden = false;
    show();
    toggle.addEventListener('click', () => {
      soundOn = !soundOn;
      try { localStorage.setItem('riffrate-zvuk', soundOn ? '1' : '0'); } catch { /* nije važno */ }
      show();
    });
  }

  const sliders = [...document.querySelectorAll('.slide input')];
  const sum = document.querySelector('[data-sum]');
  sliders.forEach((slider) => {
    slider.addEventListener('input', () => {
      slider.closest('.criterion').querySelector('output').textContent = slider.value;
      const total = sliders.reduce((acc, s) => acc + Number(s.value), 0) / sliders.length;
      sum.textContent = (Math.round(total * 10) / 10).toFixed(1).replace('.', ',');
      pluckSound(Number(slider.dataset.string), Number(slider.value));
    });
  });

  const filters = document.querySelector('[data-autosubmit]');
  filters?.querySelectorAll('select').forEach((select) => {
    select.addEventListener('change', () => filters.requestSubmit());
  });

  const beat = document.querySelector('[data-beat]');
  if (beat) setUpBeat(beat);

  function setUpBeat(root) {
    const tempo = root.querySelector('[data-tempo]');
    const play = root.querySelector('[data-play]');
    const cells = [...root.querySelectorAll('[data-step]')];
    let timer = null;
    let step = 0;
    let nextTime = 0;
    let noise;

    function envelope(time, level, length) {
      const gain = audio.createGain();
      gain.gain.setValueAtTime(level, time);
      gain.gain.exponentialRampToValueAtTime(0.001, time + length);
      gain.connect(audio.destination);
      return gain;
    }
    function tone(type, from, to, slide, time, level, length) {
      const osc = audio.createOscillator();
      osc.type = type;
      osc.frequency.setValueAtTime(from, time);
      osc.frequency.exponentialRampToValueAtTime(to, time + slide);
      osc.connect(envelope(time, level, length));
      osc.start(time);
      osc.stop(time + length);
    }
    function hiss(cutoff, time, level, length) {
      if (!noise) {
        noise = audio.createBuffer(1, audio.sampleRate / 2, audio.sampleRate);
        const data = noise.getChannelData(0);
        for (let i = 0; i < data.length; i++) data[i] = Math.random() * 2 - 1;
      }
      const source = audio.createBufferSource();
      const filter = audio.createBiquadFilter();
      source.buffer = noise;
      filter.type = 'highpass';
      filter.frequency.value = cutoff;
      source.connect(filter).connect(envelope(time, level, length));
      source.start(time);
      source.stop(time + length);
    }
    const hits = {
      hat: (time) => hiss(8000, time, 0.16, 0.05),
      roll: (time, length) => [0, 1, 2].forEach((i) => hiss(9000, time + (i * length) / 3, 0.13, 0.035)),
      snare: (time) => { hiss(1800, time, 0.3, 0.18); tone('triangle', 220, 160, 0.08, time, 0.25, 0.12); },
      808: (time) => tone('sine', 150, 46, 0.09, time, 0.6, 0.7),
    };

    // Udarci se zakazuju malo unaprijed, jer sam setInterval nije dovoljno točan za ritam.
    function schedule() {
      const length = 60 / tempo.value / 4;
      while (nextTime < audio.currentTime + 0.12) {
        const current = step;
        const time = nextTime;
        cells.filter((c) => Number(c.dataset.step) === current && c.ariaPressed === 'true')
          .forEach((c) => hits[c.dataset.track](time, length));
        setTimeout(() => {
          if (timer) cells.forEach((c) => c.classList.toggle('now', Number(c.dataset.step) === current));
        }, Math.max(0, (time - audio.currentTime) * 1000));
        nextTime += length;
        step = (step + 1) % 16;
      }
    }
    function stop() {
      clearInterval(timer);
      timer = null;
      play.textContent = 'Pusti beat';
      cells.forEach((c) => c.classList.remove('now'));
    }
    play.addEventListener('click', () => {
      if (timer) { stop(); return; }
      startAudio();
      step = 0;
      nextTime = audio.currentTime + 0.05;
      timer = setInterval(schedule, 25);
      play.textContent = 'Zaustavi';
    });
    document.addEventListener('visibilitychange', () => { if (document.hidden && timer) stop(); });
    cells.forEach((cell) => cell.addEventListener('click', () => {
      cell.ariaPressed = cell.ariaPressed === 'true' ? 'false' : 'true';
      if (!timer && cell.ariaPressed === 'true') {
        startAudio();
        hits[cell.dataset.track](audio.currentTime + 0.02, 60 / tempo.value / 4);
      }
    }));
    tempo.addEventListener('input', () => {
      root.querySelector('[data-tempo-value]').textContent = tempo.value;
    });
    root.querySelector('[data-clear]').addEventListener('click', () => {
      cells.forEach((c) => { c.ariaPressed = 'false'; });
    });
  }

  document.querySelector('[data-email]')?.addEventListener('click', (event) => {
    const address = [...event.currentTarget.dataset.email].reverse().join('');
    const link = document.createElement('a');
    link.href = `mailto:${address}`;
    link.textContent = address;
    event.currentTarget.replaceWith(link);
    link.focus();
  });
})();
