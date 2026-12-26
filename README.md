# ConceptX PDFDrop

Fix a name on an estimate, make a scanned letter searchable, or combine receipts into one PDF. PDFDrop is a free, open-source toolkit for **Windows 10 and 11**. It processes your documents on your PC without an account or file uploads.

[Download source ZIP](https://github.com/tiger1247/pdfdrop/archive/refs/heads/main.zip) · [Windows setup](#windows-setup) · [Edit existing text](#edit-existing-text) · [Full guide](CONCEPTX.md)

![ConceptX PDFDrop home screen with 16 tools for editing, converting and organizing PDFs](docs/screenshots/home.png)

## Windows setup

The GitHub ZIP contains Python source code. You need an internet connection for the initial downloads. Once installed, you can work offline, including English OCR.

1. Install [Python for Windows](https://www.python.org/downloads/windows/). Python 3.13 is the tested version. Keep the Python launcher and Tcl/Tk enabled.
2. On GitHub, choose **Code → Download ZIP**, then right-click the ZIP in File Explorer and choose **Extract All**.
3. Open the extracted folder that contains **src** and **README.md**. Type `powershell` in File Explorer’s address bar and press Enter.
4. Run these commands in order. The package installation can take a few minutes.

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install pymupdf pillow tkinterdnd2
.\.venv\Scripts\python.exe src\main.py
```

**Next time**, open PowerShell in the same folder and run only the last command. Keep the extracted folder and its `.venv` directory together.

## Edit existing text

Suppose an estimate says **Northwind Studio** and the client’s name is **Northwind Labs**.

1. Choose **Edit a PDF** and open the estimate. Click **Edit text** to see which text areas you can change.

![The estimate in Edit text mode with Northwind Studio and other editable areas outlined](docs/screenshots/editor.png)

2. Click **Northwind Studio**, type **Northwind Labs** and adjust the font, size or colour if needed. Choose **OK**. Clearing the field deletes that text.

![The replacement dialog with Northwind Labs entered and bold formatting selected](docs/screenshots/edit-text.png)

3. Check the spacing. Press **Ctrl+Z** to undo or **Ctrl+S** to save. Keep the suggested edited filename to preserve the original.

Use **Add text** for a new text box. Use **Ctrl+F** to find and replace repeated text within individual text areas. PDFDrop fits replacements into horizontal text areas using substitute fonts. Longer edits can shrink, and paragraphs do not automatically reflow.

### What if the page is a scan?

Choose **Scan to text** on the home screen or **OCR** in the editor. Run recognition on the current page or all image-only pages. The English language model is included. Pages with existing text are skipped. Check the results carefully, especially names and numbers. Correcting an OCR word clears the image behind it with white.

## More ways to use PDFDrop

| Task | Where to start |
| --- | --- |
| Combine receipts or extract selected pages | **Merge** or **Split / extract**. Drop several PDFs on the home screen to merge them. |
| Prepare a file for email | **Compress**, **Rotate pages**, **Page numbers** or **Watermark** |
| Convert and extract content | **Images → PDF**, **PDF → images**, **Extract images**, **Extract text** or **PDF to Word**. Word export preserves text only. |
| Check two versions | **Compare PDFs** creates a local HTML report of text changes. Images and layout are excluded. |
| Fill out and review a document | **Select** for form fields, **Sign** for a drawn signature, **Markup** for notes, links and redaction |
| Organize a long PDF | **Pages** for bookmarks, duplicate, crop, insert or delete. **Ctrl+G** jumps to a page. |
| Manage access | **Add password** or **Remove password** with the existing password |

> **Before sharing**
> Cropping hides margins. Area redaction does not sanitize the whole file. Review comments, attachments, form data and metadata separately. A drawn signature is a visual mark. Editing a digitally signed document can invalidate its signature.

## Troubleshooting

- **Python cannot be found** — Run `py -0p` to list installed versions. Install Python 3.13 with the launcher if it is missing.
- **Cannot open src\main.py** — Check that PowerShell is in the folder containing `src`. A ZIP can extract into two nested folders.
- **Missing module** — Rerun the package installation command above with the same virtual environment.
- **Found a bug?** [Open an issue](https://github.com/tiger1247/pdfdrop/issues) with your Windows version and reproduction steps. Use a sample document without private information.

## Development and privacy

Run `.\.venv\Scripts\python.exe tests\editor_roundtrip.py` to test editing, OCR, forms and conversions with a generated sample PDF. Windows build scripts are in [packaging](packaging/).

Preferences, recent file paths and any signature you choose to remember are stored locally. See the [privacy policy](PRIVACY.md).

Licensed under [GNU AGPL v3](LICENSE). See [third-party notices](THIRD_PARTY_NOTICES.txt) and the [English OCR model license](src/TESSERACT-LICENSE.txt).
