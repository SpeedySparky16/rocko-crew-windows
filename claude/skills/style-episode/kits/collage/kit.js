    // Shared collage helpers: a seeded random number, a torn-paper outline, and a small tilt per item.
    const ecRand = (seed, k) => { const v = Math.sin(seed * 127.1 + k * 311.7) * 43758.5453; return v - Math.floor(v); };
    const ecTorn = (seed, amp) => {
      const N = 22, p = [], f = (v) => v.toFixed(2) + "%";
      for (let k = 0; k <= N; k++) p.push(f(k / N * 100) + " " + f(ecRand(seed, k) * amp));
      for (let k = 0; k <= N; k++) p.push(f(100 - ecRand(seed, k + 40) * amp) + " " + f(k / N * 100));
      for (let k = N; k >= 0; k--) p.push(f(k / N * 100) + " " + f(100 - ecRand(seed, k + 80) * amp));
      for (let k = N; k >= 0; k--) p.push(f(ecRand(seed, k + 120) * amp) + " " + f(k / N * 100));
      return "polygon(" + p.join(", ") + ")";
    };
    const ecTilt = (seed, k, range) => (ecRand(seed, k) * 2 - 1) * range;
    const ecTear = (root, seed) => root.querySelectorAll(".torn").forEach((el, k) => { el.style.clipPath = ecTorn(seed + k, Number(el.dataset.amp || 1.6)); });
