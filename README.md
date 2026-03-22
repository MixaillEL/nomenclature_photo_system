# nomenclature_photo_system

Local Python pipeline for:
- scanning category folders with Excel nomenclature files
- exporting a normalized product catalog
- preparing search-ready product queries
- fetching and standardizing product photos to `600x600 JPG`
- writing status reports for each processed SKU

## Workflow

The project is built around this flow:

`Excel categories -> normalized catalog -> search-ready catalog -> photo fetch -> image processing -> reporting`

## Main commands

Install dependencies:

```powershell
python -m pip install -r requirements.txt
```

Inspect Excel structure:

```powershell
python .\main.py inspect
```

Export a unified catalog from category Excel files:

```powershell
python .\main.py export-catalog
```

Prepare normalized search queries:

```powershell
python .\main.py prepare-search
```

Run photo fetching:

```powershell
python .\main.py fetch-photos --max-items 50 --success-limit 20
```

Run the full pipeline:

```powershell
python .\main.py run-pipeline --max-items 50 --success-limit 20
```

Clean generated output:

```powershell
python .\main.py clean-output
```

## Project files

Core runtime:
- `main.py`
- `pipeline_runner.py`
- `photo_pipeline.py`
- `image_search.py`
- `image_validator.py`
- `image_processor.py`
- `filename_generator.py`
- `report_writer.py`
- `progress_tracker.py`

Catalog preparation:
- `inspect_excel_structure.py`
- `export_products_catalog.py`
- `prepare_search_queries.py`

Supporting utilities:
- `merchant_catalog.py`
- `review_queue_processor.py`
- `clean_photo_output.py`
- `build_*.py`

## Repository policy

This repository contains only source code and minimal configuration.

Generated local artifacts are intentionally excluded from git:
- diagnostics
- reports
- logs
- temporary files
- generated images
- local CSV/JSON outputs

## Status

The repository currently contains the working project codebase and command-line entrypoints.
Operational datasets and generated outputs remain local and are not committed.
