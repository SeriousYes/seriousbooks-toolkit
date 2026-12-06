# Contributing to SeriousBooks Toolkit

Thanks for wanting to help. This project is for indie authors, so keep things clear, small, and kind to people who are not programmers.

## What not to include

Never add unpublished manuscript text, personal data, API keys, or other secrets to the repo, to tests, or to a pull request. Use invented sample content only (the bundled `examples/sample-book` is the model). If you are reporting a bug, a tiny made-up chapter and a trimmed `book.yaml` are enough.

## Dev setup

You need **Python 3.10 or newer**. **Java 11+** is optional; it is only required if you want to run epubcheck.

```bash
git clone https://github.com/SeriousYes/seriousbooks-toolkit.git
cd seriousbooks-toolkit
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -e ".[dev]"            # dev adds pytest and epubcheck
seriousbooks --help
```

On Windows, if PowerShell will not run `Activate.ps1` because of an execution policy, you do not need to change that policy. Call `.venv\Scripts\python` and `.venv\Scripts\seriousbooks` by their full path instead. There is also a [double-click installer](install/windows/Install-SeriousBooks.bat) if you only want to use the toolkit, not develop it.

## Running tests

From the repo root:

```bash
pytest
```

This includes an epubcheck run when Java and the `epubcheck` package are available. Tests mock the Grok API and other network calls, so they should not spend money or need keys.

The GitHub Actions workflow runs the same tests on Linux, Windows and macOS.

## Style

- Match the code around what you change. Keep comments short and useful.
- Do not reformat files you are not changing.
- Prefer plain language in user-facing text (CLI help, GUI labels, error messages, the README).
- New features should work from the CLI and, when it makes sense, from the local GUI. Keep both optional.

## Sending a change

1. Open an issue first for a large idea, if you can.
2. Keep the change focused: one problem or feature per pull request.
3. Add or update tests with invented sample content.
4. Fill in the pull request template.

Bug reports and feature requests have forms under **Issues**. Please include your OS and the output of `seriousbooks --version` on a bug report.
