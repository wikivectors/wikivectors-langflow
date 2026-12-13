from lfx.custom.custom_component.component import Component
from lfx.inputs.inputs import DropdownInput, MultilineInput, SecretStrInput, StrInput
from lfx.schema.dataframe import DataFrame
from lfx.schema.message import Message
from lfx.template.field.base import Output

from lfx_wikivectors import client


class WikiVectorsCheckClaimsComponent(Component):
    display_name = "WikiVectors Check Claims"
    description = (
        "Fact-check or answer 1 to 10 claims or questions in parallel against current English Wikipedia "
        "(yes_no, choice, number, or text). Returns cited text and a table."
    )
    documentation = "https://wikivectors.com/docs/frameworks#langflow"
    icon = "BookOpenText"
    name = "WikiVectorsCheckClaims"

    inputs = [
        SecretStrInput(
            name="api_key",
            display_name="WikiVectors API Key",
            required=True,
            info="Your key from https://wikivectors.com (starts with wv_live_).",
        ),
        MultilineInput(
            name="claims",
            display_name="Claims or Questions",
            info=(
                "1 to 10 claims or factual questions, one per line, or a JSON list of check objects "
                'like [{"name": "born", "question": "What year was Ada Lovelace born?", "type": "number"}].'
            ),
            tool_mode=True,
            required=True,
        ),
        DropdownInput(
            name="check_type",
            display_name="Check Type",
            info="Default answer type for plain lines: yes_no (true/false), text, number, or choice.",
            options=["yes_no", "text", "number", "choice"],
            value="yes_no",
            advanced=True,
        ),
        StrInput(
            name="options",
            display_name="Choice Options",
            info="Comma-separated choices (2-10) when Check Type is choice.",
            value="",
            advanced=True,
        ),
    ]

    outputs = [
        Output(display_name="Text", name="text", method="check_wikipedia_claims"),
        Output(display_name="Table", name="dataframe", method="check_claims_dataframe", tool_mode=False),
    ]

    def _run(self) -> dict:
        args = (self.claims or "", self.check_type or "yes_no", self.options or "")
        cached = getattr(self, "_wv_cache", None)
        if cached is None or cached[0] != args:
            data = client.checks(self.api_key, args[0], check_type=args[1], options=args[2])
            self._wv_cache = (args, data)
            return data
        return cached[1]

    def check_wikipedia_claims(self) -> Message:
        try:
            text = client.format_checks(self._run())
        except client.WikiVectorsError as e:
            text = f"WikiVectors error ({e.code}): {e}"
        self.status = text[:500]
        return Message(text=text)

    def check_claims_dataframe(self) -> DataFrame:
        try:
            rows = client.check_rows(self._run())
        except client.WikiVectorsError as e:
            rows = [{"error": f"{e.code}: {e}"}]
        self.status = f"{len(rows)} rows"
        return DataFrame(rows)
