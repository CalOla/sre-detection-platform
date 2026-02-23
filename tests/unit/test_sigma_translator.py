"""Unit tests for the Sigma → OpenSearch Query DSL translator."""
from pathlib import Path

import pytest

from src.detections.opensearch_translator import SigmaTranslator, SigmaTranslationError

SIGMA_RULES_DIR = Path(__file__).parent.parent.parent / "sigma_rules"


class TestSigmaTranslatorModifiers:
    """Test individual modifier translations."""

    def _make_rule(self, selection: dict, condition: str = "selection") -> dict:
        return {"detection": {"selection": selection, "condition": condition}}

    def test_exact_match_single_value(self):
        translator = SigmaTranslator()
        result = translator._build_clause("EventCode", "exact", 4625)
        assert result == {"term": {"EventCode": 4625}}

    def test_exact_match_list_becomes_terms(self):
        translator = SigmaTranslator()
        result = translator._build_clause("LogonType", "exact", [3, 10])
        assert result == {"terms": {"LogonType": [3, 10]}}

    def test_contains_single_value(self):
        translator = SigmaTranslator()
        result = translator._build_clause("CommandLine", "contains", "EncodedCommand")
        assert result == {"wildcard": {"CommandLine": "*EncodedCommand*"}}

    def test_contains_list_becomes_should(self):
        translator = SigmaTranslator()
        result = translator._build_clause("CommandLine", "contains", ["-enc ", "-ec "])
        assert "bool" in result
        assert "should" in result["bool"]
        assert len(result["bool"]["should"]) == 2

    def test_startswith_single(self):
        translator = SigmaTranslator()
        result = translator._build_clause("IpAddress", "startswith", "192.168.")
        assert result == {"prefix": {"IpAddress": "192.168."}}

    def test_startswith_list_becomes_should(self):
        translator = SigmaTranslator()
        result = translator._build_clause("IpAddress", "startswith", ["10.", "172.16.", "192.168."])
        assert "bool" in result
        assert len(result["bool"]["should"]) == 3

    def test_endswith_single(self):
        translator = SigmaTranslator()
        result = translator._build_clause("Image", "endswith", "\\powershell.exe")
        assert result == {"wildcard": {"Image": "*\\powershell.exe"}}

    def test_endswith_list(self):
        translator = SigmaTranslator()
        result = translator._build_clause("Image", "endswith", ["\\cmd.exe", "\\powershell.exe"])
        assert "bool" in result
        assert len(result["bool"]["should"]) == 2

    def test_gte_modifier(self):
        translator = SigmaTranslator()
        result = translator._build_clause("Value", "gte", 90)
        assert result == {"range": {"Value": {"gte": 90}}}

    def test_unsupported_modifier_raises(self):
        translator = SigmaTranslator()
        with pytest.raises(SigmaTranslationError):
            translator._build_clause("field", "unsupported_modifier", "value")


class TestSigmaTranslatorFieldMap:
    def test_known_field_maps_correctly(self):
        translator = SigmaTranslator()
        clauses = translator._translate_selection({"TargetUserName": "administrator"})
        # TargetUserName should map to Account_Name
        assert clauses[0] == {"term": {"Account_Name": "administrator"}}

    def test_unknown_field_passes_through(self):
        translator = SigmaTranslator()
        clauses = translator._translate_selection({"CustomField": "value"})
        assert clauses[0] == {"term": {"CustomField": "value"}}


class TestSigmaTranslatorFullRules:
    """Translate actual Sigma YAML files from the repo."""

    def test_translates_windows_failed_logon_rule(self):
        rule_path = SIGMA_RULES_DIR / "brute_force" / "windows_failed_logon_burst.yml"
        if not rule_path.exists():
            pytest.skip("Sigma rule file not found")

        translator = SigmaTranslator()
        dsl = translator.translate(rule_path)

        assert "query" in dsl
        query_str = str(dsl)
        # EventCode 4625 must be in the query
        assert "4625" in query_str
        # LogonType [3, 10] must be present
        assert "LogonType" in query_str
        # Loopback filter must be in must_not
        assert "must_not" in query_str

    def test_translates_mining_pool_dns_rule(self):
        rule_path = SIGMA_RULES_DIR / "cryptomining" / "mining_pool_dns.yml"
        if not rule_path.exists():
            pytest.skip("Sigma rule file not found")

        translator = SigmaTranslator()
        dsl = translator.translate(rule_path)

        assert "query" in dsl
        query_str = str(dsl)
        assert "pool.minexmr.com" in query_str
        assert "wildcard" in query_str  # 'contains' modifier → wildcard

    def test_translates_psexec_rule(self):
        rule_path = SIGMA_RULES_DIR / "malware" / "lateral_movement_psexec.yml"
        if not rule_path.exists():
            pytest.skip("Sigma rule file not found")

        translator = SigmaTranslator()
        dsl = translator.translate(rule_path)

        assert "query" in dsl
        query_str = str(dsl)
        assert "psexec" in query_str.lower()

    def test_translates_powershell_encoded_rule(self):
        rule_path = SIGMA_RULES_DIR / "malware" / "powershell_encoded_command.yml"
        if not rule_path.exists():
            pytest.skip("Sigma rule file not found")

        translator = SigmaTranslator()
        dsl = translator.translate(rule_path)

        assert "query" in dsl
        query_str = str(dsl)
        assert "EncodedCommand" in query_str
        assert "powershell.exe" in query_str.lower()

    @pytest.mark.parametrize(
        "rule_subpath",
        [
            "brute_force/windows_failed_logon_burst.yml",
            "brute_force/apache_401_burst.yml",
            "cryptomining/mining_pool_dns.yml",
            "cryptomining/mining_port_connection.yml",
            "malware/powershell_encoded_command.yml",
            "malware/lateral_movement_psexec.yml",
            "malware/suricata_malware_alert.yml",
            "malware/sysmon_suspicious_process.yml",
        ],
    )
    def test_all_rules_translate_without_error(self, rule_subpath):
        rule_path = SIGMA_RULES_DIR / rule_subpath
        if not rule_path.exists():
            pytest.skip(f"Rule not found: {rule_subpath}")

        translator = SigmaTranslator()
        dsl = translator.translate(rule_path)
        assert "query" in dsl


class TestSigmaValidation:
    def test_valid_rule_has_no_errors(self):
        rule_path = SIGMA_RULES_DIR / "brute_force" / "windows_failed_logon_burst.yml"
        if not rule_path.exists():
            pytest.skip()
        translator = SigmaTranslator()
        errors = translator.validate(rule_path)
        assert errors == []

    def test_all_sigma_rules_validate(self):
        if not SIGMA_RULES_DIR.exists():
            pytest.skip("sigma_rules dir not found")
        translator = SigmaTranslator()
        failed = []
        for rule_path in SIGMA_RULES_DIR.rglob("*.yml"):
            errors = translator.validate(rule_path)
            if errors:
                failed.append((rule_path.name, errors))
        assert not failed, f"Rules with validation errors: {failed}"
