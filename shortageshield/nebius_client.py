"""
Nebius API client for calling NVIDIA Nemotron 3.5 Super VL.

Reads NEBIUS_API_KEY from environment, never hardcodes any key.
Defaults to nvidia/Nemotron-3.5-Super-VL model.
"""

import os
import json
from typing import Dict, List, Optional, Any, Union
import httpx
from pydantic import BaseModel, Field


class NebiusClientError(Exception):
    """Base exception for Nebius client errors."""
    pass


class NebiusConfig(BaseModel):
    """Configuration for Nebius API."""
    api_key: str = Field(..., description="Nebius API key from environment")
    base_url: str = Field(
        default="https://api.tokenfactory.nebius.com/v1",
        description="Nebius Token Factory API base URL"
    )
    model: str = Field(
        default="nvidia/Nemotron-3.5-Super-VL",
        description="Model to use for inference"
    )
    timeout: int = Field(
        default=30,
        description="Request timeout in seconds"
    )
    max_retries: int = Field(
        default=3,
        description="Maximum number of retries for failed requests"
    )


class NebiusResponse(BaseModel):
    """Structured response from Nebius API."""
    id: str
    object: str
    created: int
    model: str
    choices: List[Dict[str, Any]]
    usage: Dict[str, Any]


class NebiusClient:
    """
    Client for Nebius Token Factory API.
    
    Supports:
    - Text completion with Nemotron 3.5 Super VL
    - Vision-language multimodal inputs (via base64 encoded images)
    - Structured extraction prompts
    """
    
    def __init__(
        self,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        model: Optional[str] = None,
        timeout: int = 30,
        max_retries: int = 3
    ):
        """
        Initialize Nebius client.
        
        Args:
            api_key: Nebius API key (defaults to NEBIUS_API_KEY env var)
            base_url: API base URL
            model: Model to use
            timeout: Request timeout in seconds
            max_retries: Maximum retry attempts
        """
        self.api_key = api_key or os.getenv("NEBIUS_API_KEY")
        if not self.api_key:
            raise NebiusClientError(
                "NEBIUS_API_KEY environment variable is not set. "
                "Get your API key from https://dev.nebius.com/builders"
            )
        
        self.config = NebiusConfig(
            api_key=self.api_key,
            base_url=base_url or os.getenv("NEBIUS_BASE_URL") or "https://api.tokenfactory.nebius.com/v1",
            model=model or os.getenv("NEBIUS_MODEL") or "nvidia/Nemotron-3.5-Super-VL",
            timeout=timeout,
            max_retries=max_retries
        )
        
        self.client = httpx.Client(
            base_url=self.config.base_url,
            headers={
                "Authorization": f"Bearer {self.config.api_key}",
                "Content-Type": "application/json",
            },
            timeout=self.config.timeout,
        )
    
    def chat_completion(
        self,
        messages: List[Dict[str, str]],
        temperature: float = 0.1,
        max_tokens: int = 1000,
        **kwargs
    ) -> NebiusResponse:
        """
        Send chat completion request to Nebius API.
        
        Args:
            messages: List of message dicts with 'role' and 'content'
            temperature: Sampling temperature (0.0 to 2.0)
            max_tokens: Maximum tokens to generate
            **kwargs: Additional parameters for the API
        
        Returns:
            NebiusResponse object
        """
        payload = {
            "model": self.config.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            **kwargs
        }
        
        try:
            response = self.client.post(
                "/chat/completions",
                json=payload
            )
            response.raise_for_status()
            data = response.json()
            return NebiusResponse(**data)
        except httpx.HTTPStatusError as e:
            raise NebiusClientError(
                f"Nebius API error {e.response.status_code}: {e.response.text}"
            ) from e
        except httpx.RequestError as e:
            raise NebiusClientError(f"Request failed: {e}") from e
    
    @staticmethod
    def _parse_json_message(response: NebiusResponse) -> Dict[str, Any]:
        """Parse strict JSON from Nemotron 3.5 Super VL responses, tolerating code fences and reasoning traces."""
        choice0 = response.choices[0]
        msg = choice0["message"] if isinstance(choice0, dict) else choice0.message
        content = (msg.get("content") if isinstance(msg, dict) else getattr(msg, "content", None)) or ""
        cleaned = content.strip()
        if cleaned.startswith("```"):
            cleaned = cleaned.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
        if cleaned:
            try:
                return json.loads(cleaned)
            except json.JSONDecodeError:
                start = cleaned.find("{")
                end = cleaned.rfind("}")
                if start != -1 and end > start:
                    return json.loads(cleaned[start : end + 1])

        # Fallback: check reasoning_content if a reasoning model hit max_tokens right before emitting content
        reasoning = (
            (msg.get("reasoning_content") or msg.get("reasoning"))
            if isinstance(msg, dict)
            else (getattr(msg, "reasoning_content", None) or getattr(msg, "reasoning", None))
        ) or ""
        start = reasoning.rfind("{")
        end = reasoning.rfind("}")
        if start != -1 and end > start:
            return json.loads(reasoning[start : end + 1])
        raise json.JSONDecodeError("Empty JSON content in model response", cleaned, 0)

    def extract_drug_label_info_with_meta(
        self,
        image_base64: Optional[str] = None,
        image_url: Optional[str] = None,
        text_description: Optional[str] = None,
        image_mime_type: str = "image/jpeg",
    ) -> Dict[str, Any]:
        """Extract structured drug label fields and return Nebius request telemetry alongside them."""
        content_parts = []

        if image_base64:
            data_url = (
                image_base64
                if image_base64.startswith("data:")
                else f"data:{image_mime_type};base64,{image_base64}"
            )
            content_parts.append({
                "type": "image_url",
                "image_url": {"url": data_url},
            })
        elif image_url:
            content_parts.append({
                "type": "image_url",
                "image_url": {"url": image_url},
            })

        if text_description:
            content_parts.append({
                "type": "text",
                "text": text_description,
            })

        system_prompt = """You are a hospital pharmacy technician AI. Extract the following fields from the image or text:
- drug_name (generic + brand)
- strength_concentration (e.g., "40 mg/mL")
- volume (e.g., "10 mL vial")
- salt_form (e.g., "sodium succinate", "acetate")
- ndc (if visible)
- route (IV, IM, PO, etc.)
- preservative (e.g., "benzyl alcohol 0.9%", or "preservative-free" if stated)
- expiration / lot (if visible)

Be concise and return strict JSON only with these exact field names. If a field is not legible, return null. Do not hallucinate.
Example output: {"drug_name": "norepinephrine bitartrate", "strength_concentration": "4 mg/4 mL", "volume": "4 mL vial", "salt_form": "bitartrate", "ndc": "12345-678-90", "route": "IV", "preservative": null, "expiration": "2025-12-31"}"""

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": content_parts},
        ] if content_parts else [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": "Please extract drug information from this label."},
        ]

        # Nemotron 3.5 Super VL uses reasoning tokens prior to final JSON; allocate 4096 tokens
        response = self.chat_completion(
            messages=messages,
            temperature=0.1,
            max_tokens=4096,
            response_format={"type": "json_object"},
        )

        try:
            extracted_data = self._parse_json_message(response)
            return {
                "extracted": extracted_data,
                "request_id": response.id,
                "model": response.model,
                "usage": response.usage,
                "endpoint": f"{self.config.base_url}/chat/completions",
            }
        except (json.JSONDecodeError, KeyError, IndexError, AttributeError, TypeError) as e:
            raise NebiusClientError(f"Failed to parse extraction response: {e}") from e

    def extract_drug_label_info(
        self,
        image_base64: Optional[str] = None,
        image_url: Optional[str] = None,
        text_description: Optional[str] = None,
        image_mime_type: str = "image/jpeg",
    ) -> Dict[str, Any]:
        """
        Extract structured drug information from label image or text.
        
        Uses Nemotron 3.5 Super VL for multimodal understanding.
        """
        return self.extract_drug_label_info_with_meta(
            image_base64=image_base64,
            image_url=image_url,
            text_description=text_description,
            image_mime_type=image_mime_type,
        )["extracted"]
    
    def verify_substitution_safety(
        self,
        original_drug: Dict[str, Any],
        substitute_drug: Dict[str, Any],
        patient_context: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Use LLM to verify substitution safety with reasoning.
        
        This provides the "second opinion" LLM verification layer.
        
        Args:
            original_drug: Original drug information
            substitute_drug: Substitute drug information
            patient_context: Patient context (optional)
        
        Returns:
            Dict with safety assessment and rationale
        """
        system_prompt = """You are a clinical pharmacist reviewing a drug shortage substitution.
Analyze the safety of substituting the original drug with the proposed alternative.
Consider: therapeutic equivalence, dosing adjustments, route compatibility, contraindications, and patient-specific factors.

Provide your assessment in this exact JSON format:
{
  "verdict": "SAFE" | "CONDITIONAL" | "UNSAFE",
  "confidence": "HIGH" | "MEDIUM" | "LOW",
  "rationale": "Detailed clinical rationale",
  "recommendations": ["List", "of", "specific", "recommendations"],
  "monitoring_parameters": ["Parameters", "to", "monitor"],
  "warnings": ["Any", "specific", "warnings"]
}"""
        
        user_content = f"""Original Drug: {json.dumps(original_drug, indent=2)}
Substitute Drug: {json.dumps(substitute_drug, indent=2)}"""
        
        if patient_context:
            user_content += f"\nPatient Context: {json.dumps(patient_context, indent=2)}"
        
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_content}
        ]
        
        response = self.chat_completion(
            messages=messages,
            temperature=0.2,  # Low temperature for disciplined clinical assessment
            max_tokens=4096,
            response_format={"type": "json_object"}
        )
        
        try:
            assessment = self._parse_json_message(response)
            return assessment
        except (json.JSONDecodeError, KeyError, IndexError, AttributeError, TypeError) as e:
            raise NebiusClientError(f"Failed to parse safety assessment: {e}") from e
    
    def close(self):
        """Close the HTTP client."""
        if self.client:
            self.client.close()
    
    def __enter__(self):
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()


# Optional Tavily search verifier integration
class TavilyVerifier:
    """
    Optional Tavily search integration for real-time grounding.
    
    Requires TAVILY_API_KEY environment variable.
    """

    AUTHORITATIVE_DOMAINS = [
        "fda.gov",
        "ashp.org",
        "dailymed.nlm.nih.gov",
        "accessdata.fda.gov",
        "drugshortages.ca",
    ]
    
    def __init__(self, api_key: Optional[str] = None):
        """
        Initialize Tavily verifier.
        
        Args:
            api_key: Tavily API key (defaults to TAVILY_API_KEY env var)
        """
        self.api_key = api_key or os.getenv("TAVILY_API_KEY")
        if not self.api_key:
            raise NebiusClientError(
                "TAVILY_API_KEY environment variable is not set. "
                "Get your API key from https://app.tavily.com"
            )
        
        try:
            from tavily import TavilyClient
            self.client = TavilyClient(api_key=self.api_key)
        except ImportError:
            raise NebiusClientError(
                "Tavily Python client not installed. "
                "Install with: pip install tavily-python"
            )
    
    def search_drug_shortage_info(
        self,
        drug_name: str,
        salt_form: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Search for current drug shortage information.
        
        Args:
            drug_name: Generic or brand name of drug
            salt_form: Salt form (optional)
        
        Returns:
            Dict with search results and citations
        """
        query = f"FDA drug shortage {drug_name}"
        if salt_form:
            query += f" {salt_form}"
        
        try:
            response = self.client.search(
                query=query,
                search_depth="basic",
                max_results=5,
                include_answer=True,
                include_raw_content=False,
                include_images=False,
                include_domains=self.AUTHORITATIVE_DOMAINS,
            )
            
            # Defense-in-depth domain filter for authoritative regulatory sources
            authoritative_results = []
            for result in response.get("results", []):
                url = result.get("url", "")
                if any(domain in url for domain in self.AUTHORITATIVE_DOMAINS):
                    authoritative_results.append(result)
            
            return {
                "query": query,
                "has_shortage_info": len(authoritative_results) > 0,
                "results": authoritative_results[:3],  # Top 3 authoritative
                "answer": response.get("answer"),
                "citations": [r.get("url") for r in authoritative_results[:3]],
                "tools_used": ["tavily.search"],
            }
        except Exception as e:
            raise NebiusClientError(f"Tavily search failed: {e}") from e

    def extract_regulatory_spl(self, urls: List[str], max_chars: int = 1200) -> List[Dict[str, Any]]:
        """Use Tavily Extract to pull verbatim FDA SPL / ASHP warning excerpts from authoritative URLs."""
        clean_urls = [u for u in urls if u and any(d in u for d in self.AUTHORITATIVE_DOMAINS)][:2]
        if not clean_urls or not hasattr(self.client, "extract"):
            return []
        try:
            resp = self.client.extract(urls=clean_urls)
            extracted = []
            for item in resp.get("results", []):
                raw = (item.get("raw_content") or "").strip()
                extracted.append(
                    {
                        "url": item.get("url"),
                        "excerpt": raw[:max_chars],
                    }
                )
            return extracted
        except Exception:
            return []

    def ground_and_extract(
        self,
        drug_name: str,
        salt_form: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Run two-stage Tavily Search -> Tavily Extract regulatory grounding pipeline."""
        search_result = self.search_drug_shortage_info(drug_name=drug_name, salt_form=salt_form)
        extracted_docs = self.extract_regulatory_spl(search_result.get("citations", []))
        tools_used = list(search_result.get("tools_used", ["tavily.search"]))
        if extracted_docs:
            tools_used.append("tavily.extract")
        return {
            **search_result,
            "extracted_documents": extracted_docs,
            "tools_used": tools_used,
        }


# Factory function for easy client creation
def create_nebius_client(**kwargs) -> NebiusClient:
    """Create a Nebius client with default configuration."""
    return NebiusClient(**kwargs)