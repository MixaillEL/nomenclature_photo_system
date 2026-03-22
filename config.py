from dataclasses import dataclass
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent


@dataclass(frozen=True)
class FetcherConfig:
    input_csv: Path = PROJECT_ROOT / "search_ready_output" / "products_search_ready.csv"
    output_dir: Path = PROJECT_ROOT / "photo_mvp_output"
    checkpoint_path: Path = output_dir / "checkpoint.json"
    final_state_path: Path = output_dir / "final_state.json"
    success_limit: int = 20
    max_items: int = 50
    start_index: int = 0
    sleep_seconds: float = 0.8
    skip_existing: bool = False
    recheck_existing: bool = False


@dataclass(frozen=True)
class AppConfig:
    source_root: Path = Path(r"c:\Фріланс завдання НОМЕНКЛАТУРА")
    diagnostics_dir: Path = PROJECT_ROOT / "diagnostics_output"
    normalized_dir: Path = PROJECT_ROOT / "normalized_output"
    search_ready_dir: Path = PROJECT_ROOT / "search_ready_output"
    photo_output_dir: Path = PROJECT_ROOT / "photo_mvp_output"
    logs_dir: Path = PROJECT_ROOT / "logs"
    temp_dir: Path = PROJECT_ROOT / "temp"
    source_rules_path: Path = PROJECT_ROOT / "photo_source_rules.json"
    merchant_catalog_path: Path = PROJECT_ROOT / "merchant_catalog.csv"
    fetcher: FetcherConfig = FetcherConfig()


def get_config() -> AppConfig:
    return AppConfig()
