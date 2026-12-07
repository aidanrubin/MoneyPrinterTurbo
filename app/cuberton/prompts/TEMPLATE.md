EPISODE PROMPT
(Before writing: apply the "Standing audit fixes" in /mnt/project-files/cuberton-town/Episode-Prompt-Format.md,
the single source of truth for episode prompts: locked wpm, 4-6 s reveal hold, Shots: line, tag/caption safety,
6+ frame flickers, Joe's deadpan face, DONE WHEN.)
Episode: (number)
Title: (3-5 words)
Part: (blank, or "1 of 2" / "2 of 2")
Continues from / into: (episode numbers, or blank)
Hook line: "In this town, ..." (under 10 words after "In this town")
Story shape: (one line: rule, ladder, twist, ending)
Ending: loop | cliffhanger (for a cliffhanger, give the bridge line and the word to cut on)
Pace: town | slow (default town: a slow "In this town," open, then trend speed; slow is opt-in)
Chant: no | yes (default no. "yes" uses the HUSS chant from the locked file huss_chant_v4.mp3. HUSS is Cuberton's chant, used in some episodes, not every one.)
Cast: (bible names; mark anyone hands-only or hidden)
Beat-by-beat: (numbered lines: time | where + shot | what we see | "narration" | sfx)
New props or graphics: (each with a one-line look)
New characters: (each as a NEW CHARACTER block, see Paste 15, or blank)
New places: (each as a TOWN REQUEST, or blank)
Lore added: (bullets)
Cover text: (3-6 words)
Post caption: (one or two lines)

Notes for the importer (python -m app.cuberton --make app/cuberton/prompts/epNNN.md):
- where = a location id (corner, bakery, green, townhall, main_street, town_wide, barbershop, opal_porch,
  narrator_house, townhall_clock) or a plate id (overhead, corner_wide, narrator_house, bakery_counter,
  barber_chair, opal_porch, steps_lineup, clock_nine, townhall_long, green_pond).
- shot = WIDE, MEDIUM, CLOSE-UP, REACTION, INSERT, HIGH ANGLE, LOW ANGLE, DICE LOW, TOP-DOWN,
  OVER-SHOULDER, PULL-BACK REVEAL, REVEAL HOLD, LOOP. Write HELD after the time for a held beat.
- sfx = a library name (tick, bing, poof, bonk, pop, thud, whoosh, stamp, ding, bark, whistle, snip, door,
  boing, sizzle, bubble, deflate, scratch, click, slam, chime), optionally `on "word"`.
- Rough mode: give only "Idea: <one or two sentences>" (plus Episode:) and --make writes the full prompt first.
