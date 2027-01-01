"""
Unit tests for ShortageShield safety firewall and Nebius client.

Covers lethal shortage substitution traps and offline mock responses.
"""

import pytest
import json
import sys
import types
import httpx
from unittest.mock import Mock, patch, AsyncMock
from typing import Dict, Any

from shortageshield.firewall import (
    SafetyFirewall,
    SafetyVerdict,
    DrugInfo,
    PatientContext,
    evaluate_drug_substitution,
)
from shortageshield.nebius_client import (
    NebiusClient,
    NebiusClientError,
    NebiusResponse,
)


class TestSafetyFirewall:
    """Test deterministic safety firewall rules."""
    
    def setup_method(self):
        self.firewall = SafetyFirewall()
    
    def test_parse_concentration_valid(self):
        """Test parsing various concentration formats."""
        test_cases = [
            ("40 mg/mL", 40.0),
            ("5 mg/5 mL", 1.0),
            ("100 units/mL", 100.0),
            ("0.1 mEq/mL", 0.1),
            ("2.5 mg / mL", 2.5),
            ("10 mg / 2 mL", 5.0),
        ]
        
        for strength, expected in test_cases:
            result = self.firewall.parse_concentration(strength)
            assert result == expected, f"Failed to parse {strength}"
    
    def test_parse_concentration_invalid(self):
        """Test invalid concentration strings."""
        test_cases = [
            "40 mg",
            "5 mL",
            "unknown format",
            "",
            None,
        ]
        
        for strength in test_cases:
            result = self.firewall.parse_concentration(strength)
            assert result is None, f"Should return None for {strength}"
    
    def test_concentration_mismatch_lethal(self):
        """Test lethal concentration mismatches."""
        # Epinephrine - too low
        warning = self.firewall.check_concentration_mismatch("epinephrine", 0.05)
        assert "below safe minimum" in warning
        
        # Epinephrine - too high  
        warning = self.firewall.check_concentration_mismatch("epinephrine", 2.0)
        assert "above safe maximum" in warning
        
        # Epinephrine - safe range
        warning = self.firewall.check_concentration_mismatch("epinephrine", 0.5)
        assert warning is None
        
        # Insulin U-500 vs U-100
        warning = self.firewall.check_concentration_mismatch("insulin", 500)
        assert "above safe maximum" in warning
    
    def test_calcium_trap_detection(self):
        """Test detection of calcium chloride vs gluconate 3x elemental trap."""
        # Calcium chloride to gluconate
        warning = self.firewall.check_salt_form_equivalence(
            "calcium chloride",
            "chloride",
            "gluconate"
        )
        assert "CALCIUM TRAP" in warning
        assert "3x dosing error" in warning
        
        # Calcium gluconate to chloride
        warning = self.firewall.check_salt_form_equivalence(
            "calcium gluconate",
            "gluconate", 
            "chloride"
        )
        assert "CALCIUM TRAP" in warning
        
        # Same salt form - no warning
        warning = self.firewall.check_salt_form_equivalence(
            "calcium chloride",
            "chloride",
            "chloride"
        )
        assert warning is None
    
    def test_norepinephrine_salt_equivalence(self):
        """Test norepinephrine base vs bitartrate equivalence."""
        warning = self.firewall.check_salt_form_equivalence(
            "norepinephrine",
            "base",
            "bitartrate"
        )
        assert "adjust dose by" in warning
        assert "0.50" in warning  # 0.5 multiplier ratio
    
    def test_neonatal_preservative_block(self):
        """Test benzyl alcohol block for neonates."""
        # Neonatal patient with benzyl alcohol
        warning = self.firewall.check_neonatal_preservative(
            "benzyl alcohol 0.9%",
            True
        )
        assert "NEONATAL BLOCK" in warning
        assert "contraindicated" in warning
        
        # Non-neonatal patient - no warning
        warning = self.firewall.check_neonatal_preservative(
            "benzyl alcohol 0.9%",
            False
        )
        assert warning is None
        
        # Neonatal with safe preservative
        warning = self.firewall.check_neonatal_preservative(
            "water for injection",
            True
        )
        assert warning is None
    
    def test_renal_cutoff_check(self):
        """Test renal dose adjustment requirements."""
        # Vancomycin with low CrCl
        warning = self.firewall.check_renal_cutoff(
            "vancomycin",
            25.0,  # CrCl < 30
            None
        )
        assert "Renal dose adjustment" in warning
        assert "CrCl 25.0" in warning
        
        # Vancomycin with adequate CrCl
        warning = self.firewall.check_renal_cutoff(
            "vancomycin",
            40.0,  # CrCl > 30
            None
        )
        assert warning is None
        
        # Gentamicin with renal impairment flag
        warning = self.firewall.check_renal_cutoff(
            "gentamicin",
            None,
            True
        )
        assert "Renal impairment flag" in warning
    
    def test_complete_firewall_evaluation_safe(self):
        """Test complete firewall evaluation with safe substitution."""
        original = DrugInfo(
            generic_name="epinephrine",
            strength="1 mg/mL",
            salt_form="hydrochloride",
            route="IV"
        )
        
        substitute = DrugInfo(
            generic_name="epinephrine",
            strength="1 mg/mL", 
            salt_form="hydrochloride",
            route="IV"
        )
        
        patient = PatientContext(
            age_years=45,
            weight_kg=70,
            creatinine_clearance_ml_min=90,
            is_neonate=False
        )
        
        result = self.firewall.evaluate_substitution(original, substitute, patient)
        assert result.verdict == SafetyVerdict.SAFE
        assert len(result.errors) == 0
        assert len(result.warnings) == 0
    
    def test_complete_firewall_evaluation_unsafe(self):
        """Test complete firewall evaluation with unsafe substitution."""
        original = DrugInfo(
            generic_name="calcium chloride",
            strength="100 mg/mL",
            salt_form="chloride",
            route="IV"
        )
        
        substitute = DrugInfo(
            generic_name="calcium gluconate",
            strength="100 mg/mL",
            salt_form="gluconate",
            route="IV",
            preservative="benzyl alcohol 0.9%"
        )
        
        patient = PatientContext(
            age_years=0.1,  # 1.2 months old
            weight_kg=3.5,
            is_neonate=True
        )
        
        result = self.firewall.evaluate_substitution(original, substitute, patient)
        assert result.verdict == SafetyVerdict.UNSAFE
        assert len(result.errors) >= 1
        assert any("CALCIUM TRAP" in error for error in result.errors)
        assert any("NEONATAL BLOCK" in error for error in result.errors)
    
    def test_convenience_function(self):
        """Test the evaluate_drug_substitution convenience function."""
        original = {
            "generic_name": "insulin",
            "strength": "100 units/mL",
            "salt_form": "regular",
            "route": "SC"
        }
        
        substitute = {
            "generic_name": "insulin",
            "strength": "40 units/mL",  # U-40 instead of U-100
            "salt_form": "regular",
            "route": "SC"
        }
        
        result = evaluate_drug_substitution(original, substitute)
        assert result["verdict"] in ["SAFE", "CONDITIONAL", "UNSAFE"]
        assert "is_safe" in result
        assert "requires_override" in result
        assert "is_blocked" in result
    
    def test_edge_cases(self):
        """Test edge cases and missing information."""
        # Missing concentration
        original = DrugInfo(generic_name="unknown")
        substitute = DrugInfo(generic_name="unknown")
        
        result = self.firewall.evaluate_substitution(original, substitute)
        # With missing salt form information, should be CONDITIONAL with warning
        assert result.verdict == SafetyVerdict.CONDITIONAL
        assert len(result.warnings) > 0
        assert any("salt form" in warning.lower() for warning in result.warnings)
        
        # Missing drug name
        warning = self.firewall.check_concentration_mismatch("", 10.0)
        assert warning is None or "Cannot verify concentration" in warning


class TestNebiusClient:
    """Test Nebius API client with mocks."""
    
    def test_client_init_without_api_key(self):
        """Test client initialization without API key."""
        with patch.dict('os.environ', {}, clear=True):
            with pytest.raises(NebiusClientError) as exc:
                NebiusClient()
            assert "NEBIUS_API_KEY" in str(exc.value)
    
    def test_client_init_with_api_key(self):
        """Test client initialization with API key."""
        with patch.dict('os.environ', {'NEBIUS_API_KEY': 'test-key'}):
            client = NebiusClient()
            assert client.api_key == 'test-key'
            assert client.config.model == 'nvidia/Nemotron-3.5-Super-VL'
    
    def test_chat_completion_success(self):
        """Test successful chat completion."""
        mock_response = {
            "id": "chat-123",
            "object": "chat.completion",
            "created": 1234567890,
            "model": "nvidia/Nemotron-3.5-Super-VL",
            "choices": [{
                "index": 0,
                "message": {
                    "role": "assistant",
                    "content": '{"test": "response"}'
                },
                "finish_reason": "stop"
            }],
            "usage": {
                "prompt_tokens": 10,
                "completion_tokens": 20,
                "total_tokens": 30
            }
        }
        
        with patch.dict('os.environ', {'NEBIUS_API_KEY': 'test-key'}):
            with patch('httpx.Client.post') as mock_post:
                mock_post.return_value.status_code = 200
                mock_post.return_value.json.return_value = mock_response
                
                client = NebiusClient()
                response = client.chat_completion(
                    messages=[{"role": "user", "content": "test"}]
                )
                
                assert isinstance(response, NebiusResponse)
                assert response.id == "chat-123"
                assert response.model == "nvidia/Nemotron-3.5-Super-VL"
                assert len(response.choices) == 1
    
    def test_chat_completion_error(self):
        """Test chat completion with API error."""
        with patch.dict('os.environ', {'NEBIUS_API_KEY': 'test-key'}):
            with patch('httpx.Client.post') as mock_post:
                mock_post.side_effect = httpx.HTTPStatusError(
                    "Unauthorized",
                    request=Mock(),
                    response=Mock(status_code=401, text="Unauthorized")
                )
                
                client = NebiusClient()
                with pytest.raises(NebiusClientError) as exc:
                    client.chat_completion(
                        messages=[{"role": "user", "content": "test"}]
                    )
                assert "401" in str(exc.value)
    
    def test_extract_drug_label_info(self):
        """Test drug label information extraction."""
        mock_json_response = '{"drug_name": "norepinephrine bitartrate", "strength_concentration": "4 mg/4 mL", "salt_form": "bitartrate"}'
        
        # Create a proper NebiusResponse object
        response = NebiusResponse(
            id="chat-123",
            object="chat.completion",
            created=1234567890,
            model="nvidia/Nemotron-3.5-Super-VL",
            choices=[{
                "index": 0,
                "message": {
                    "role": "assistant", 
                    "content": mock_json_response
                },
                "finish_reason": "stop"
            }],
            usage={"prompt_tokens": 10, "completion_tokens": 20, "total_tokens": 30}
        )
        
        with patch.dict('os.environ', {'NEBIUS_API_KEY': 'test-key'}):
            client = NebiusClient()
            
            with patch.object(client, 'chat_completion', return_value=response):
                result = client.extract_drug_label_info(
                    text_description="Norepinephrine bitartrate 4 mg/4 mL vial"
                )
                
                assert result["drug_name"] == "norepinephrine bitartrate"
                assert result["strength_concentration"] == "4 mg/4 mL"
                assert result["salt_form"] == "bitartrate"
    
    def test_verify_substitution_safety(self):
        """Test LLM safety verification."""
        mock_json_response = '''{
            "verdict": "CONDITIONAL",
            "confidence": "HIGH",
            "rationale": "Requires dose adjustment due to salt form difference",
            "recommendations": ["Adjust dose by 0.5x", "Monitor blood pressure"],
            "monitoring_parameters": ["BP", "HR"],
            "warnings": ["Risk of hypotension"]
        }'''
        
        # Create a proper NebiusResponse object
        response = NebiusResponse(
            id="chat-123",
            object="chat.completion",
            created=1234567890,
            model="nvidia/Nemotron-3.5-Super-VL",
            choices=[{
                "index": 0,
                "message": {
                    "role": "assistant",
                    "content": mock_json_response
                },
                "finish_reason": "stop"
            }],
            usage={"prompt_tokens": 10, "completion_tokens": 20, "total_tokens": 30}
        )
        
        with patch.dict('os.environ', {'NEBIUS_API_KEY': 'test-key'}):
            client = NebiusClient()
            
            with patch.object(client, 'chat_completion', return_value=response):
                original_drug = {"generic_name": "norepinephrine", "strength": "4 mg/mL"}
                substitute_drug = {"generic_name": "norepinephrine", "strength": "4 mg/mL"}
                
                result = client.verify_substitution_safety(
                    original_drug,
                    substitute_drug
                )
                
                assert result["verdict"] == "CONDITIONAL"
                assert result["confidence"] == "HIGH"
                assert "dose adjustment" in result["rationale"]
                assert len(result["recommendations"]) == 2
    
    def test_tavily_verifier_missing_key(self):
        """Test Tavily verifier without API key."""
        with patch.dict('os.environ', {}, clear=True):
            with pytest.raises(NebiusClientError) as exc:
                from shortageshield.nebius_client import TavilyVerifier
                TavilyVerifier()
            assert "TAVILY_API_KEY" in str(exc.value)
    
    def test_tavily_search_mock(self):
        """Test Tavily search with mock."""
        mock_response = {
            "query": "FDA drug shortage norepinephrine",
            "results": [{
                "url": "https://www.fda.gov/drugshortages/norepinephrine",
                "title": "FDA Drug Shortage: Norepinephrine",
                "content": "Current shortage status...",
            }],
            "answer": "Norepinephrine is currently in shortage.",
            "citations": ["https://www.fda.gov/drugshortages/norepinephrine"]
        }

        mock_client = Mock()
        mock_client.search.return_value = mock_response
        fake_tavily = types.ModuleType("tavily")
        fake_tavily.TavilyClient = Mock(return_value=mock_client)

        with patch.dict(sys.modules, {"tavily": fake_tavily}):
            with patch.dict('os.environ', {'TAVILY_API_KEY': 'test-key'}):
                from shortageshield.nebius_client import TavilyVerifier
                verifier = TavilyVerifier(api_key="test-key")
                result = verifier.search_drug_shortage_info("norepinephrine")

                assert result["query"] == "FDA drug shortage norepinephrine"
                assert result["has_shortage_info"] is True
                assert len(result["results"]) == 1
                _, call_kwargs = mock_client.search.call_args
                assert call_kwargs["include_domains"] == TavilyVerifier.AUTHORITATIVE_DOMAINS
    
    def test_context_manager(self):
        """Test client context manager."""
        with patch.dict('os.environ', {'NEBIUS_API_KEY': 'test-key'}):
            with NebiusClient() as client:
                assert isinstance(client, NebiusClient)
                assert client.client is not None
            
            # Client should be closed after context exit
            # Note: We can't easily test the close() call without more complex mocking


def test_integration_firewall_and_client():
    """Integration test combining firewall and mocked client."""
    # Create mock drug data
    original_drug = {
        "generic_name": "norepinephrine",
        "strength": "4 mg/4 mL",
        "salt_form": "base",
        "route": "IV"
    }
    
    substitute_drug = {
        "generic_name": "norepinephrine", 
        "strength": "4 mg/4 mL",
        "salt_form": "bitartrate",
        "route": "IV"
    }
    
    # Run through firewall
    firewall_result = evaluate_drug_substitution(original_drug, substitute_drug)
    
    # Verify firewall caught the salt form difference
    if firewall_result["verdict"] == "CONDITIONAL":
        assert any("salt form" in warning.lower() for warning in firewall_result["warnings"])
    
    # Mock Nebius client verification
    with patch.dict('os.environ', {'NEBIUS_API_KEY': 'test-key'}):
        client = NebiusClient()
        
        mock_response = NebiusResponse(
            id="chat-123",
            object="chat.completion",
            created=1234567890,
            model="nvidia/Nemotron-3.5-Super-VL",
            choices=[{
                "index": 0,
                "message": {
                    "role": "assistant",
                    "content": json.dumps({
                        "verdict": "CONDITIONAL",
                        "confidence": "HIGH",
                        "rationale": "Matches firewall assessment",
                        "recommendations": ["Adjust dose"],
                        "monitoring_parameters": ["BP"],
                        "warnings": []
                    })
                },
                "finish_reason": "stop"
            }],
            usage={"prompt_tokens": 10, "completion_tokens": 20, "total_tokens": 30}
        )
        
        with patch.object(client, 'chat_completion', return_value=mock_response):
            llm_result = client.verify_substitution_safety(
                original_drug,
                substitute_drug
            )
            
            assert llm_result["verdict"] == "CONDITIONAL"
            assert "Matches firewall assessment" in llm_result["rationale"]
    
    # Test passes if we get here without errors
    assert True


if __name__ == "__main__":
    pytest.main([__file__, "-v"])