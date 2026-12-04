# Minecraft Redub

Have you ever wanted to redub Minecraft with your own voice? No? Well now you can!

<!-- put a screenshot here later -->

## How to Use

```bash
python minecraftRedub.py
```

- Select a sound, set of sounds, or choose from a bundle of preselected sounds to begin
- Listen to the existing minecraft audio, and then record your own take with just a button press
- Edit your take through the GUI before moving on to the next sound!
- Repeat this until you're done!!!

## Requirements

- Python 3.10 or newer
- A microphone
- Python packages listed in [requirements.txt](requirements.txt): `numpy`, `sounddevice`, `soundfile`
- tkinter and PortAudio (see notes at top of `requirements.txt` if you're on Linux cuz theres some extra work)
- Minecraft already installed

## Installation

```bash
git clone [your repository URL]
cd minecraftRedub
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

## Setup

Launch Minecraft at least once (get a version up so that audio is loaded). On this program's startup, we find your  install and reads the audio index and `objects/` folder.

By default it uses the newest version available.

## Using the resource pack

Pressing the "Compress Contents" button turns it into a .zip. Drop that .zip file in `.minecraft/resourcepacks/` and enable it in game to see your dreams come true.

## Dev log

Check in [walkthrough.md](walkthrough.md) for more.

## Contributing

[CONTRIBUTING.md](CONTRIBUTING.md).

## License

MIT, see [LICENSE](LICENSE).
