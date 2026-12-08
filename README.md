
# 🍃 Hafez Fortune Generator

A Python script that automatically generates beautifully formatted Hafez fortunes using Persian Nastaliq calligraphy and a custom-designed Yalda PDF template.

![Sample fortune](docs/sample.png)

## ✨ About

Preparing 100 Hafez fortunes manually can be a repetitive and time-consuming task.

I created this project to automate the process of placing Hafez's poems and their interpretations into a pre-designed Yalda template, generating ready-to-use PDF files in just a few seconds.

The script automatically adjusts font sizes and text layout to fit each fortune inside the designated areas of the template.

## 🚀 Features

- **Automatic Layout:** Places poems and interpretations inside the predefined template, with justified hemistichs and justified interpretation text.
- **Smart Font Sizing:** Finds the largest font size (up to a per-font maximum) that fits each text box.
- **Nastaliq Typography:** Supports three Persian Nastaliq fonts: Mehr, Gulzar, and Noto Nastaliq Urdu.
- **Smart Poem Trimming:** Shortens longer poems while preserving the opening verses and the final verse (Maqta), when available.
- **Flexible Selection:** Generate a specific number of fortunes, select individual fortunes, or choose random ones.
- **Multiple Output Options:** Export all fortunes into a single PDF or generate separate PDFs for each fortune.
- **PNG Previews:** Optionally export PDF pages as PNG images.
- **Layout Report:** Reports font sizes and identifies text that may not fit properly.

## 🛠️ Technologies

- Python 3.10+
- Playwright (Chromium / Chrome / Edge)
- pikepdf
- HTML & CSS

## 📁 Project Structure

```text
Hafez-Fortune-Generator/
│
├── make_fal.py
├── fal_yalda_A5.pdf
├── ghazal.json
├── requirements.txt
├── README.md
├── .gitignore
│
├── Mehr.ttf
├── Gulzar-Regular.ttf
├── NotoNastaliqUrdu.ttf
│
├── docs/
│   └── sample.png
│
└── out/                      # generated automatically (not in the repo)
    ├── fal_yalda.pdf
    └── selected_ids.txt
```

## ⚙️ Installation

1. Clone the repository:

```bash
git clone https://github.com/ElnazTJ/Hafez-Fortune-Generator.git
cd Hafez-Fortune-Generator
```

2. Install dependencies:

```bash
pip install -r requirements.txt
```

3. Browser: the script renders the text with Chromium. It first tries Playwright's own Chromium, and automatically falls back to **Google Chrome or Microsoft Edge** installed on your system. Either:

```bash
playwright install chromium
```

or, if that download is blocked in your region (HTTP 403), just make sure Chrome or Edge is installed - no extra step needed.

## ▶️ Usage

Generate the default 100 fortunes:

```bash
python make_fal.py
```

### Available Options

| Command         | Description                                                      |
| --------------- | ---------------------------------------------------------------- |
| `--count 150`   | Generate 150 fortunes                                            |
| `--all`         | Generate all 480 fortunes                                        |
| `--random 20`   | Select 20 random fortunes                                        |
| `--ids 1 7 25`  | Generate specific fortunes                                       |
| `--font gulzar` | Change the Nastaliq font                                         |
| `--max-beyts 0` | Keep complete poems without trimming                             |
| `--split`       | Save each fortune as a separate PDF                              |
| `--png`         | Also export PNG previews (combined PDF only, not with `--split`) |
| `--out output`  | Specify a custom output directory                                |

### Supported Fonts

- `mehr` (default)
- `gulzar`
- `noto`

Example:

```bash
python make_fal.py --count 100 --font gulzar
```

Generate individual PDF files:

```bash
python make_fal.py --split
```

Export PNG previews (requires `pypdfium2`, included in `requirements.txt`):

```bash
python make_fal.py --png
```

## 📄 Input Files

The script requires the following files alongside `make_fal.py`:

- `fal_yalda_A5.pdf` – The pre-designed Yalda template.
- `ghazal.json` – Hafez's poems and their interpretations.
- Nastaliq font files – The font files used for rendering the text.

## 📦 Output

By default, generated files are saved in the `out/` directory:

- `fal_yalda.pdf` – A single PDF containing all selected fortunes.
- `selected_ids.txt` – The original IDs of the selected fortunes.

With the `--split` option, each fortune is saved as an individual PDF.

## 📜 Credits

- **Nastaliq Fonts:** Mehr, Gulzar, and Noto Nastaliq Urdu.
- **Poem & Interpretation Data:** [HafezPoems](https://github.com/iamomiid/HafezPoems)
- **Yalda PDF Template:** Designed by me.

---

Made with ❤️ for Yalda Night and the poetry of Hafez, as the Secretary of the Computer Science Association at Shahrekord University.