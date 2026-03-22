# nomenclature_photo_system

Python project for:
- scanning category folders with Excel nomenclature files
- normalizing product records
- preparing search queries
- fetching and standardizing product photos to `600x600 JPG`
- writing processing reports

## Main entrypoints

```powershell
python .\main.py inspect
python .\main.py export-catalog
python .\main.py prepare-search
python .\main.py fetch-photos --max-items 50 --success-limit 20
python .\main.py run-pipeline --max-items 50 --success-limit 20
python .\main.py clean-output
```

## Requirements

```powershell
python -m pip install -r requirements.txt
```

## Notes

- Generated CSV, JSON, logs, images and diagnostics are excluded from git.
- The repository is intended to contain only source code and minimal project configuration.
