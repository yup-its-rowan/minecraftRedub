from pathlib import Path

#buncha bullshit goes here
APP_TITLE = "minecraft redub"
ALTERNATE_APP_TITLES = [
	"MINECRAFT REDUB",
	"minecraft redubski",
	"mimecrafl redvb"
]
BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_ASSETS_ROOT = Path("compressContents") / "assets"
SETTINGS_FILE = BASE_DIR / "redub.settings.json"  # which Minecraft folder + version is linked
DEFAULT_BUNDLES_DIR = BASE_DIR / "defaultBundles" #generated from the index when missing
CUSTOM_BUNDLES_DIR = BASE_DIR / "customBundles"
DEFAULT_RECORD_DELAY_SECONDS = 0.75
DEFAULT_SAMPLE_RATE = 44100
MAX_DISK_SAMPLE_RATE = 48000 #need to keep track of the diff, can cause issues
OGG_WRITE_BLOCK_FRAMES = 16384 #genuinely lost as to how the block size fixes the library issue
