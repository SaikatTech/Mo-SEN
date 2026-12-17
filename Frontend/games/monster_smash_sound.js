window.MonsterSmashAudio = (() => {
  let musicTimer = null;
  let musicStep = 0;
  const musicNotes = [523.25, 659.25, 783.99, 659.25, 587.33, 698.46, 880, 698.46, 523.25, 659.25, 783.99, 1046.5, 880, 783.99, 659.25, 587.33];

  function tone(frequency, type, duration, volume = 0.13, slideTo = null) {
    if (!window.SFX || window.SFX.muted) return;
    window.SFX.playTone(frequency, type, duration, volume, slideTo);
  }

  function sequence(notes, type = "triangle", duration = 0.16, volume = 0.15, spacing = 95) {
    notes.forEach((note, index) => {
      window.setTimeout(() => tone(note, type, duration, volume), index * spacing);
    });
  }

  return {
    startMusic() {
      if (musicTimer !== null) return;
      musicStep = 0;
      musicTimer = window.setInterval(() => {
        const note = musicNotes[musicStep % musicNotes.length];
        tone(note, "triangle", 0.28, 0.035);
        if (musicStep % 4 === 0) tone(130.81, "sine", 0.42, 0.018);
        musicStep += 1;
      }, 460);
    },
    stopMusic() {
      if (musicTimer === null) return;
      window.clearInterval(musicTimer);
      musicTimer = null;
    },
    spawn() {
      sequence([659.25, 880, 1046.5], "sine", 0.12, 0.09, 75);
    },
    eggSpawn() {
      sequence([523.25, 698.46, 880, 1174.66], "sine", 0.18, 0.1, 120);
    },
    eggCrack() {
      tone(520, "triangle", 0.12, 0.14, 220);
      window.setTimeout(() => tone(880, "sine", 0.22, 0.12), 80);
    },
    coinRain() {
      sequence([784, 988, 1174.66, 1318.51], "sine", 0.18, 0.15, 70);
    },
    hit(skin) {
      const sounds = {
        slime: () => tone(230, "triangle", 0.13, 0.18, 430),
        stone: () => {
          tone(165, "sine", 0.18, 0.2, 55);
          tone(440, "triangle", 0.1, 0.08);
        },
        lava: () => tone(360, "sawtooth", 0.18, 0.1, 95),
        ice: () => sequence([988, 784, 1174], "sine", 0.16, 0.11, 55),
        golden: () => sequence([659.25, 880, 1174.66, 1318.51], "sine", 0.2, 0.13, 85),
        boss: () => tone(220, "triangle", 0.2, 0.16, 480)
      };
      (sounds[skin] || sounds.slime)();
    },
    miniBoss() {
      sequence([220, 293.66, 392], "triangle", 0.2, 0.12, 110);
    },
    transform() {
      sequence([392, 523.25, 698.46, 880], "sine", 0.25, 0.13, 100);
    },
    teamCombo() {
      [523.25, 659.25, 783.99, 1046.5].forEach((note, index) => {
        window.setTimeout(() => tone(note, "triangle", 0.35, 0.12), index * 75);
      });
    },
    heartLost() {
      tone(330, "sine", 0.35, 0.19, 110);
      window.setTimeout(() => tone(164.81, "triangle", 0.2, 0.11, 82), 130);
    },
    heartRestore() {
      sequence([523.25, 659.25, 783.99, 1046.5], "sine", 0.2, 0.15, 105);
    },
    combo() {
      sequence([523.25, 659.25, 783.99, 1046.5], "triangle", 0.14, 0.16, 75);
    },
    bossWarning() {
      sequence([392, 523.25, 659.25], "sine", 0.17, 0.11, 310);
    },
    bossAttack() {
      tone(280, "sawtooth", 0.3, 0.09, 95);
    },
    bossDefeat() {
      sequence([523.25, 659.25, 783.99, 1046.5, 1318.51], "triangle", 0.28, 0.2, 125);
    }
  };
})();
