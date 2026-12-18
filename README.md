# Murmur

Make a copy of your own voice and have it read anything, on your own PC.

![Reading lines in Murmur](docs/my-voice.png)

Everything stays with you. Murmur has no accounts, no servers and no tracking. You record on your PC, train on your own Google account, and speak on your PC again.

## Start

You need Windows 10 or 11, [Python](https://www.python.org/downloads/) 3.9 or newer, a microphone and about 17 GB of free space. An NVIDIA graphics card makes speaking faster.

1. Download this project and unpack it.
2. Open `Start Murmur.bat`. Murmur opens in your browser.
3. **My voice:** name your voice, choose where to keep it, and read the lines. Twelve are enough to start, all sixty sound better. You can also add recordings you already have.
4. **Train my voice:** Murmur prepares everything and opens Google Colab. Press **Runtime → Run all** once and allow Google Drive. When it finishes, the voice appears in Murmur by itself.
5. **Settings → Voice engine → Install:** downloads the engine that speaks (5.7 GB, once).
6. **Speak:** type or paste a script and press Generate.

Murmur speaks English.

## Where your data goes

| What | Where it is kept |
|---|---|
| Recordings, trained voices, saved audio | One folder you choose: on your PC, or in your own Google Drive |
| Training | Google Colab, signed in as you |
| Speaking | Your PC |
| Settings and the engine | This project's `data` and `engine` folders, which git ignores |

Google Drive works through [Google Drive for desktop](https://www.google.com/drive/download/), so Murmur never asks for your Google password or access to your account. Without it, Murmur shows you two files to add to Colab by hand, and picks up the finished voice from your Downloads folder.

Generated audio is only saved when you press Save, unless you turn on automatic saving in Settings.

## Training, step by step

`app/train.ipynb` is the notebook. For each training, Murmur makes a copy with your settings filled in.

1. Finds your recordings
2. Installs the training tools
3. Converts your recordings, and cuts and transcribes any long ones
4. Studies your voice
5. Learns how you sound
6. Learns how you speak
7. Packs the voice and sends it back

Colab can't be started by another app, which is why you press Run all yourself. If it disconnects, press Run all again: with Google Drive, finished steps are kept.

## Freeing space and starting over

Settings ends with a **Danger zone**. Every button there asks twice, and none of them deletes your recordings, so you can always train again.

- **Free up engine space** deletes the parts of the engine only training uses (speech recognition, vocal separation and training-only models). Training happens on Colab, so your PC doesn't need them. Murmur first sets them aside and has your voice say a word; only if that works are they deleted, otherwise everything is put back. Getting them back means downloading the engine again.
- **Remove the voice engine** deletes the engine. Install it again from Settings to speak.
- **Start over** deletes the engine, every trained voice, the files made for training and your saved audio. Recordings, uploads and settings stay.

Murmur only deletes an engine it installed itself.

## Use it responsibly

Only copy a voice that is yours, or that you have clear permission to use. Open voice files only from people you trust, because a trained voice can contain code that runs when it loads.

## Inside

| File | What it does |
|---|---|
| `app/server.py` | Serves the page to this PC only |
| `app/library.py` | Voices, recordings and training files |
| `app/engine.py` | Installs and runs the voice engine |
| `app/cleanup.py` | The Danger zone: free space, remove the engine, start over |
| `app/train.ipynb` | The Colab training |
| `app/prompts.json` | The lines people read |
| `app/web/` | The page |

Built on [GPT-SoVITS](https://github.com/RVC-Boss/GPT-SoVITS) (MIT licence). The fonts are Geist, Manrope, Newsreader and JetBrains Mono, under the SIL Open Font License; the licences are in `app/web/fonts`.

## Licence

Murmur is released under the [MIT licence](LICENSE). The picture on the About page (`app/web/icons/me.jpg`) is the author's own NFT artwork and isn't covered by it: replace it if you publish your own copy.
