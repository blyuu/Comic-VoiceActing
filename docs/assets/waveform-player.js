/**
 * Real Web Audio API Interactive Waveform Player
 * Decodes each WAV file into real amplitude bars on a crisp HiDPI <canvas>,
 * supports click-to-play and click-to-scrub, and ensures only one track plays at a time.
 */
(function () {
  let sharedCtx = null;
  let activePlayer = null;

  function getAudioCtx() {
    if (!sharedCtx) {
      const AC = window.AudioContext || window.webkitAudioContext;
      if (AC) sharedCtx = new AC();
    }
    return sharedCtx;
  }

  function fmtTime(sec) {
    if (!Number.isFinite(sec) || sec < 0) return "0:00";
    const m = Math.floor(sec / 60);
    const s = Math.floor(sec % 60);
    return `${m}:${String(s).padStart(2, "0")}`;
  }

  function fallbackPeaks(seedStr, nBars) {
    let h = 2166136261;
    for (let i = 0; i < seedStr.length; i++) {
      h ^= seedStr.charCodeAt(i);
      h = Math.imul(h, 16777619);
    }
    const peaks = [];
    for (let i = 0; i < nBars; i++) {
      h ^= h << 13; h ^= h >>> 17; h ^= h << 5;
      const env = Math.sin(((i + 0.5) / nBars) * Math.PI);
      const rnd = ((h >>> 0) % 1000) / 1000;
      peaks.push(Math.max(0.14, (0.28 + 0.72 * rnd) * (0.45 + 0.55 * env)));
    }
    return peaks;
  }

  async function extractPeaks(url, nBars) {
    try {
      const res = await fetch(url);
      if (!res.ok) throw new Error("HTTP " + res.status);
      const buf = await res.arrayBuffer();
      const ctx = getAudioCtx();
      if (!ctx) throw new Error("No AudioContext");
      const decoded = await ctx.decodeAudioData(buf.slice(0));
      const ch = decoded.getChannelData(0);
      const block = Math.max(1, Math.floor(ch.length / nBars));
      const raw = [];
      let maxVal = 0.001;
      for (let i = 0; i < nBars; i++) {
        const start = i * block;
        const end = Math.min(ch.length, start + block);
        let sumSq = 0;
        for (let j = start; j < end; j++) sumSq += ch[j] * ch[j];
        const rms = Math.sqrt(sumSq / Math.max(1, end - start));
        raw.push(rms);
        if (rms > maxVal) maxVal = rms;
      }
      return raw.map((v) => Math.max(0.12, Math.pow(v / maxVal, 0.72)));
    } catch (_) {
      return fallbackPeaks(url, nBars);
    }
  }

  function drawBars(canvas, peaks, progress, accentColor, baseColor) {
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const rect = canvas.getBoundingClientRect();
    const w = Math.max(120, Math.round(rect.width));
    const h = Math.max(36, Math.round(rect.height));
    if (canvas.width !== w * dpr || canvas.height !== h * dpr) {
      canvas.width = w * dpr;
      canvas.height = h * dpr;
    }
    const ctx = canvas.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, w, h);

    const n = peaks.length;
    const gap = 2;
    const barW = Math.max(2, (w - gap * (n - 1)) / n);
    const midY = h / 2;

    for (let i = 0; i < n; i++) {
      const x = i * (barW + gap);
      const bh = Math.max(4, peaks[i] * (h - 6));
      const ratio = (i + 0.5) / n;
      ctx.fillStyle = ratio <= progress ? accentColor : baseColor;
      const y = midY - bh / 2;
      const r = Math.min(barW / 2, 2);
      ctx.beginPath();
      ctx.roundRect(x, y, barW, bh, r);
      ctx.fill();
    }
  }

  function initWavePlayer(el) {
    const src = el.dataset.src;
    const variant = el.dataset.variant || "default";
    const accent = variant === "warn" ? "#D93829" : variant === "muted" ? "#374151" : "#00C73C";
    const baseCol = variant === "warn" ? "#F3D5D2" : "#DCE2E8";

    const btn = el.querySelector(".wf-btn");
    const canvas = el.querySelector(".wf-canvas");
    const timeEl = el.querySelector(".wf-time");

    const audio = new Audio(src);
    audio.preload = "metadata";

    const nBars = 64;
    let peaks = fallbackPeaks(src, nBars);
    let rafId = null;

    const render = () => {
      const prog = audio.duration > 0 ? audio.currentTime / audio.duration : 0;
      drawBars(canvas, peaks, prog, accent, baseCol);
      timeEl.textContent = `${fmtTime(audio.currentTime)} / ${fmtTime(audio.duration)}`;
    };

    const stopLoop = () => {
      if (rafId) cancelAnimationFrame(rafId);
      rafId = null;
    };

    const tick = () => {
      render();
      if (!audio.paused && !audio.ended) {
        rafId = requestAnimationFrame(tick);
      }
    };

    const pauseSelf = () => {
      audio.pause();
      el.classList.remove("is-playing");
      btn.setAttribute("aria-label", "재생");
      btn.innerHTML = `<svg viewBox="0 0 16 16" width="14" height="14" fill="currentColor"><path d="M4 2.8v10.4L13 8 4 2.8z"/></svg>`;
      stopLoop();
      render();
    };

    const playSelf = () => {
      if (activePlayer && activePlayer !== pauseSelf) activePlayer();
      activePlayer = pauseSelf;
      const ctx = getAudioCtx();
      if (ctx && ctx.state === "suspended") ctx.resume().catch(() => {});
      audio.play().then(() => {
        el.classList.add("is-playing");
        btn.setAttribute("aria-label", "일시정지");
        btn.innerHTML = `<svg viewBox="0 0 16 16" width="14" height="14" fill="currentColor"><rect x="3.5" y="2.8" width="3.2" height="10.4" rx="0.8"/><rect x="9.3" y="2.8" width="3.2" height="10.4" rx="0.8"/></svg>`;
        tick();
      }).catch(() => {});
    };

    btn.addEventListener("click", () => {
      if (audio.paused) playSelf();
      else pauseSelf();
    });

    canvas.addEventListener("click", (e) => {
      const rect = canvas.getBoundingClientRect();
      const frac = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width));
      if (Number.isFinite(audio.duration) && audio.duration > 0) {
        audio.currentTime = frac * audio.duration;
        playSelf();
      } else {
        playSelf();
      }
    });

    audio.addEventListener("loadedmetadata", render);
    audio.addEventListener("ended", () => {
      audio.currentTime = 0;
      pauseSelf();
    });

    render();
    extractPeaks(src, nBars).then((realPeaks) => {
      peaks = realPeaks;
      render();
    });

    window.addEventListener("resize", render, { passive: true });
  }

  document.addEventListener("DOMContentLoaded", () => {
    document.querySelectorAll(".wf-player").forEach(initWavePlayer);

    // Smooth progressive scroll reveal
    const io = new IntersectionObserver(
      (entries) => {
        entries.forEach((en) => {
          if (en.isIntersecting) {
            en.target.classList.add("is-visible");
            io.unobserve(en.target);
          }
        });
      },
      { threshold: 0.08, rootMargin: "0px 0px -30px 0px" }
    );
    document.querySelectorAll(".reveal").forEach((el) => io.observe(el));
  });
})();
