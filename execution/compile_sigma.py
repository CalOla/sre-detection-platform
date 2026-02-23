"""
Compile Sigma YAML rules to OpenSearch Query DSL JSON files.

Usage:
    python execution/compile_sigma.py --rules-dir sigma_rules/ --output-dir .tmp/compiled_rules/
    python execution/compile_sigma.py --validate-only sigma_rules/brute_force/windows_failed_logon_burst.yml
"""
import argparse
import json
import logging
import sys
from pathlib import Path

# Allow running from repo root
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.detections.opensearch_translator import SigmaTranslator, SigmaTranslationError

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger(__name__)


def compile_rule(rule_path: Path, output_dir: Path) -> dict:
    """Translate one Sigma rule and write the DSL to a JSON file. Returns the DSL."""
    translator = SigmaTranslator()
    dsl = translator.translate(rule_path)
    output_dir.mkdir(parents=True, exist_ok=True)
    output_file = output_dir / f"{rule_path.stem}.json"
    output_file.write_text(json.dumps(dsl, indent=2))
    log.info("compiled rule=%s output=%s", rule_path.name, output_file)
    return dsl


def compile_all(rules_dir: Path, output_dir: Path) -> tuple[int, int]:
    """Compile all rules in rules_dir. Returns (success_count, error_count)."""
    success = 0
    errors = 0
    for rule_path in sorted(rules_dir.rglob("*.yml")):
        try:
            compile_rule(rule_path, output_dir / rule_path.parent.name)
            success += 1
        except SigmaTranslationError as exc:
            log.error("translation_error rule=%s error=%s", rule_path.name, exc)
            errors += 1
        except Exception as exc:
            log.error("unexpected_error rule=%s error=%s", rule_path.name, exc)
            errors += 1
    return success, errors


def validate_rule(rule_path: Path) -> list[str]:
    """Validate a Sigma rule without compiling. Returns list of error messages."""
    translator = SigmaTranslator()
    return translator.validate(rule_path)


def main() -> None:
    parser = argparse.ArgumentParser(description="Compile Sigma rules to OpenSearch Query DSL")
    parser.add_argument("--rules-dir", default="sigma_rules/", help="Directory of Sigma YAML files")
    parser.add_argument(
        "--output-dir", default=".tmp/compiled_rules/", help="Output directory for compiled JSON"
    )
    parser.add_argument(
        "--validate-only",
        metavar="RULE_PATH",
        help="Validate a single rule file without compiling",
    )
    args = parser.parse_args()

    if args.validate_only:
        rule_path = Path(args.validate_only)
        if not rule_path.exists():
            log.error("file_not_found path=%s", rule_path)
            sys.exit(1)
        errors = validate_rule(rule_path)
        if errors:
            for err in errors:
                log.error("validation_error rule=%s error=%s", rule_path.name, err)
            sys.exit(1)
        log.info("validation_passed rule=%s", rule_path.name)
        return

    rules_dir = Path(args.rules_dir)
    output_dir = Path(args.output_dir)

    if not rules_dir.exists():
        log.error("rules_dir_not_found path=%s", rules_dir)
        sys.exit(1)

    success, errors = compile_all(rules_dir, output_dir)
    log.info("compile_complete success=%d errors=%d", success, errors)

    if errors > 0:
        sys.exit(1)


if __name__ == "__main__":
    main()
