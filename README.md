# Murmur

Make a copy of your own voice and have it read anything, on your own computer.

![Reading lines in Murmur](docs/my-voice.png)

Everything stays with you. Murmur has no accounts, no servers and no tracking. You record on your computer, train on your own Google account, and speak on your computer again.

## Start

Murmur runs on Windows, macOS and Linux. You need [Python](https://www.python.org/downloads/) 3.9 or newer, a microphone and some free space for the voice engine. An NVIDIA graphics card makes speaking faster (Windows and Linux).

### Install on Windows

Windows 10 or 11, about 17 GB free while installing (11 GB after).

1. Download this project and unpack it.
2. Open `Start Murmur.bat`. Murmur opens in your browser.
3. **Settings → Voice engine → Install** downloads the official ready-made GPT-SoVITS package (5.7 GB, once).

### Install on Mac

macOS 12 or newer, Apple Silicon or Intel, about 5 GB free while installing (3 GB after).

1. Download this project and unpack it.
2. Double-click `Start Murmur.command`. The first time, macOS may ask you to allow it: open **System Settings → Privacy & Security** and choose **Open Anyway**. If Python is missing, macOS offers to install Apple's command line tools, which include it.
3. **Settings → Voice engine → Install** builds the engine for your Mac. Macs speak on the processor: a sentence takes a few seconds.

### Install on Linux

Any recent 64-bit distribution (Ubuntu, Debian, Fedora, Arch and others), about 11 GB free while installing with an NVIDIA card (7 GB after), or 6 GB without (3 GB after).

```sh
cd murmur
./start-murmur.sh
```

**Settings → Voice engine → Install** builds the engine in its own folder. It brings its own Python 3.10, PyTorch and ffmpeg, so nothing on your system is changed; removing the folder removes everything. For an NVIDIA card, install the card's driver first (`nvidia-smi` should work). Choosing folders uses `zenity` or `kdialog` if you have one, which most desktops do.

### Then, on every system

1. **My voice:** name your voice, choose where to keep it, and read the lines. Twelve are enough to start, all sixty sound better. You can also add recordings you already have.
2. **Train my voice:** Murmur prepares everything and opens Google Colab. Press **Runtime → Run all** once. When it finishes, the voice appears in Murmur by itself.
3. **Speak:** type or paste a script and press Generate.

Murmur speaks English.

## Where your data goes

| What | Where it is kept |
|---|---|
| Recordings, trained voices, saved audio | One folder you choose: on your computer, or in a cloud app's synced folder |
| Training | Google Colab, signed in as you |
| Speaking | Your computer |
| Settings and the engine | This project's `data` and `engine` folders, which git ignores |

Murmur works with the folder each cloud app keeps on your computer: **Google Drive, iCloud Drive, OneDrive, Dropbox, Proton Drive, IDrive, Box, MEGA, pCloud and Nextcloud**. It finds the ones you have, puts a `Murmur` folder inside, and the app syncs it to your own account. Murmur never signs in to these services or asks for a password.

Google Drive (with [Google Drive for desktop](https://www.google.com/drive/download/)) is the one Colab can open by itself, so training starts in one click. With any other choice, Murmur shows you two files to add to Colab by hand, and picks up the finished voice from your Downloads folder.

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

- **Free up engine space** deletes the parts of the engine only training uses (speech recognition, vocal separation and training-only models). Training happens on Colab, so your computer doesn't need them. Murmur first sets them aside and has your voice say a word; only if that works are they deleted, otherwise everything is put back. Getting them back means downloading the engine again. On macOS and Linux there's nothing to free: Murmur only installs what speaking uses.
- **Remove the voice engine** deletes the engine. Install it again from Settings to speak.
- **Start over** deletes the engine, every trained voice, the files made for training and your saved audio. Recordings, uploads and settings stay.

Murmur only deletes an engine it installed itself.

## Use it responsibly

Only copy a voice that is yours, or that you have clear permission to use.

Trained voices are PyTorch files, and those can carry code. Before a voice file is used, Murmur reads it without running it and refuses it if it holds anything other than voice data. Still, open voice files only from people you trust.

## Security

- Murmur's page and its voice engine only listen to this computer (127.0.0.1). The page refuses requests from other websites, and the engine needs a random key that Murmur makes each time it starts, so a web page can't use either.
- Everything Murmur downloads is checked: the Windows engine package and, on macOS and Linux, micromamba and the base models against fixed fingerprints, and GPT-SoVITS at a fixed commit.
- Murmur has no accounts and sends nothing anywhere. Cloud storage works through each app's own synced folder.

Found a problem? Please report it privately through GitHub's **Security → Report a vulnerability** on this repository.

## Inside

| File | What it does |
|---|---|
| `app/server.py` | Serves the page to this computer only |
| `app/library.py` | Voices, recordings and training files |
| `app/engine.py` | Installs and runs the voice engine |
| `app/source_engine.py` | Builds the engine on macOS and Linux |
| `app/platforms.py` | What differs between Windows, macOS and Linux |
| `app/clouds.py` | Finds cloud apps' synced folders |
| `app/cleanup.py` | The Danger zone: free space, remove the engine, start over |
| `app/train.ipynb` | The Colab training |
| `app/prompts.json` | The lines people read |
| `app/web/` | The page |

Built on [GPT-SoVITS](https://github.com/RVC-Boss/GPT-SoVITS) (MIT licence). The fonts are Geist, Manrope, Newsreader and JetBrains Mono, under the SIL Open Font License; the licences are in `app/web/fonts`.

## Licence

Murmur is released under the [MIT licence](LICENSE). The picture on the About page (`app/web/icons/me.jpg`) is the author's own NFT artwork and isn't covered by it: replace it if you publish your own copy.
