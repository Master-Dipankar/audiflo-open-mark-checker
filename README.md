# AudiFlo open mark checker

[AudiFlo](https://audiflo.app) turns books into audiobooks with computer-generated voices. Every audio file its
desktop app (Mac and Windows) exports carries an inaudible **open mark** in its sound, saying the file is AudiFlo's
computer-generated speech. This checker tells whether a file carries it. It is free, it runs on your own computer, and
it needs nothing from AudiFlo: the mark's key is public, in `audiflo_open_mark.py`.

The mark carries no information about the person who made the file, the computer or the book: only "made by AudiFlo".

## Use

Needs Python 3.9 or later, numpy, and [ffmpeg](https://ffmpeg.org) (to read any audio format).

```sh
pip install -r requirements.txt
python audiflo_open_mark.py <file> [<file> ...]
```

Any format ffmpeg reads works: MP3, M4A/M4B, WAV, OGG, FLAC, the sound of a video. The first 10 minutes are read.

```text
chapter-01.mp3: AudiFlo's open mark found: AudiFlo computer-generated speech (score 27.4)
interview.m4a: not found (score 2.1)
clip.mp3: unclear: check a longer piece (score 4.8)
```

## What the score means

| Score | Answer |
|---|---|
| 6 or more | The mark is there |
| 4 to 6 | Unclear: check a longer piece, or the original file |
| below 4 | Not found |

Measured on 570 unmarked recordings and voice files (1,732 pieces of 20 seconds to whole files), the highest score
without the mark was 4.4.

## How well it survives

Checked with four of AudiFlo's voices (a man, a woman, a girl and a boy), 5 minutes each:

| After | A whole file | Any 30 s piece |
|---|---|---|
| Nothing (as exported) | found (31-34) | found (9.3-10.5) |
| AAC at 48 kbps | found (26-33) | found (7.3-9.8) |
| MP3 at 64 kbps | found (21-33) | found (6.1-9.7) |
| MP3 at 32 kbps | found (12-23) | sometimes not (2.3-6.4) |

Longer pieces give surer answers. The mark is in the sound between 4.5 and 7 kHz, so it is lost when that part of the
sound is gone: telephone-quality audio (8 kHz), very heavy compression, or a filter that removes the high
frequencies. A changed speed or pitch also hides it.

**What an answer doesn't say.** "Not found" doesn't prove the speech is human: it may come from another program, or
the mark may have been removed. "Found" means the sound came from AudiFlo, or that someone copied the mark onto it
(the key is public, so this is possible on purpose).

## Content Credentials

The same files also carry Content Credentials (C2PA), a signed statement inside the file: "made by AudiFlo, computer
speech". Any C2PA tool reads them, for example [contentcredentials.org/verify](https://contentcredentials.org/verify).
They are lost when a file is converted; the open mark stays.

## How it works

Spread spectrum. The sound is taken to 16 kHz and filtered to 4.5-7 kHz. The mark is in blocks of 0.2 s (3,200
samples): each block holds a guide pattern (the same in every block) and one of 32 patterns, positive or negative as a
known sequence says, so a copy of the mark lasts 6.4 s and copies follow each other through the file. The mark is
about 40 dB quieter than the speech, follows the speech's own loudness, and is absent in pauses.

The checker finds where the blocks fall with the guide pattern, reads each block against its pattern, and measures how
well the readings agree with the known sequence, in standard deviations: the score.

The patterns come from a public seed (`0x41464F4D`, "AFOM"). This is version 1 of the mark; a later version would
have its own seed and name, and this checker would keep reading version 1.

## Tests

```sh
python -m unittest discover tests
```

`samples/audiflo_sample.mp3` is a minute exported by AudiFlo's desktop app.

## Licence

MIT. See `LICENSE`.
