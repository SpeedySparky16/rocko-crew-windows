    // Shared science helpers: seeded random numbers and a set of drifting bubbles placed once from a seed.
    const ecRand = (seed, k) => { const v = Math.sin(seed * 127.1 + k * 311.7) * 43758.5453; return v - Math.floor(v); };
    const ecBubbles = (tl, host, seed, count, dur, colours) => {
      for (let k = 0; k < count; k++) {
        const b = document.createElement("div"), r = 26 + ecRand(seed, k) * 70;
        b.className = "bub";
        Object.assign(b.style, { width: r * 2 + "px", height: r * 2 + "px", left: (ecRand(seed, k + 20) * 1840 - r + 40) + "px",
          top: (160 + ecRand(seed, k + 40) * 860) + "px", color: "var(--" + colours[k % colours.length] + ")" });
        host.appendChild(b);
        tl.fromTo(b, { y: 0, scale: 0.85 }, { y: -(90 + ecRand(seed, k + 60) * 140), scale: 1, duration: dur, ease: "none" }, 0);
      }
    };
