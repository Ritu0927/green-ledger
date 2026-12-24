# Local OCR worker

Use the Apple silicon environment described in the [root guide](../../README.md#run-locally). The PostgreSQL build requires the command-line compiler toolchain. Ollama should serve locally on its default loopback port. Install the worker separately from the API using the python.org macOS Python 3.13 framework. A Homebrew interpreter can install the packages but fail when the sandbox launches the extraction worker.

```sh
/Library/Frameworks/Python.framework/Versions/3.13/bin/python3.13 -m venv document_intelligence/.ocr
document_intelligence/.ocr/bin/python -m pip install -r document_intelligence/requirements-ocr.txt
document_intelligence/.ocr/bin/python -m document_intelligence.setup_ocr
```

The setup utility retrieves and checks the configured model artifacts. The default worker path is relative to the project. Use the original configured environment if available. No model weights belong in the publication tree. The application requires no external document-processing service. This stack was exercised locally on macOS, with no portability claim for other platforms.
