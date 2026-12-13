from lfx.custom.custom_component.component import Component
from lfx.inputs.inputs import MessageTextInput, SecretStrInput
from lfx.schema.dataframe import DataFrame
from lfx.schema.message import Message
from lfx.template.field.base import Output

from lfx_wikivectors import client


class WikiVectorsFactsComponent(Component):
    display_name = "WikiVectors Facts"
    description = (
        "Get structured infobox facts for a Wikipedia page (born, died, population, area, founders, capital). "
        "Follows redirects. Outputs text and a table."
    )
    documentation = "https://wikivectors.com/docs/frameworks#langflow"
    icon = "BookOpenText"
    name = "WikiVectorsFacts"

    inputs = [
        SecretStrInput(
            name="api_key",
            display_name="WikiVectors API Key",
            required=True,
            info="Your key from https://wikivectors.com (starts with wv_live_).",
        ),
        MessageTextInput(
            name="title",
            display_name="Page Title",
            info="A Wikipedia page title, such as Tokyo or Ada Lovelace.",
            tool_mode=True,
            required=True,
        ),
    ]

    outputs = [
        Output(display_name="Text", name="text", method="get_wikipedia_facts"),
        Output(display_name="Table", name="dataframe", method="facts_dataframe", tool_mode=False),
    ]

    def _run(self) -> dict:
        args = (self.title or "",)
        cached = getattr(self, "_wv_cache", None)
        if cached is None or cached[0] != args:
            data = client.facts(self.api_key, args[0])
            self._wv_cache = (args, data)
            return data
        return cached[1]

    def get_wikipedia_facts(self) -> Message:
        try:
            text = client.format_facts(self._run())
        except client.WikiVectorsError as e:
            text = f"WikiVectors error ({e.code}): {e}"
        self.status = text[:500]
        return Message(text=text)

    def facts_dataframe(self) -> DataFrame:
        try:
            rows = client.fact_rows(self._run())
        except client.WikiVectorsError as e:
            rows = [{"error": f"{e.code}: {e}"}]
        self.status = f"{len(rows)} rows"
        return DataFrame(rows)
