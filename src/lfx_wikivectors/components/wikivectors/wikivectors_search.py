from lfx.custom.custom_component.component import Component
from lfx.inputs.inputs import IntInput, MessageTextInput, SecretStrInput
from lfx.schema.dataframe import DataFrame
from lfx.schema.message import Message
from lfx.template.field.base import Output

from lfx_wikivectors import client


class WikiVectorsSearchComponent(Component):
    display_name = "WikiVectors Search"
    description = (
        "Search current English Wikipedia in plain English. Returns the best paragraphs, "
        "each with its page link, revision link and license. Updated within the hour."
    )
    documentation = "https://wikivectors.com/docs/frameworks#langflow"
    icon = "BookOpenText"
    name = "WikiVectorsSearch"

    inputs = [
        SecretStrInput(
            name="api_key",
            display_name="WikiVectors API Key",
            required=True,
            info="Your key from https://wikivectors.com (starts with wv_live_).",
        ),
        MessageTextInput(
            name="query",
            display_name="Query",
            info="A question or topic in plain English.",
            tool_mode=True,
            required=True,
        ),
        IntInput(
            name="limit",
            display_name="Results",
            info="How many paragraphs to return (1-20).",
            value=5,
            advanced=True,
        ),
        IntInput(
            name="max_age_days",
            display_name="Max Age (days)",
            info="Only paragraphs whose text changed in the last N days. 0 = any age.",
            value=0,
            advanced=True,
        ),
    ]

    outputs = [
        Output(display_name="Text", name="text", method="search_wikipedia"),
        Output(display_name="Table", name="dataframe", method="search_dataframe", tool_mode=False),
    ]

    def _run(self) -> dict:
        # The Text and Table outputs share one API call per set of inputs. An agent
        # calling the tool again with a new query gets a new call.
        args = (self.query or "", self.limit or 5, self.max_age_days or None)
        cached = getattr(self, "_wv_cache", None)
        if cached is None or cached[0] != args:
            data = client.search(self.api_key, args[0], limit=args[1], max_age_days=args[2])
            self._wv_cache = (args, data)
            return data
        return cached[1]

    def search_wikipedia(self) -> Message:
        try:
            text = client.format_search(self._run())
        except client.WikiVectorsError as e:
            text = f"WikiVectors error ({e.code}): {e}"
        self.status = text
        return Message(text=text)

    def search_dataframe(self) -> DataFrame:
        try:
            rows = client.search_rows(self._run())
        except client.WikiVectorsError as e:
            rows = [{"error": f"{e.code}: {e}"}]
        self.status = f"{len(rows)} rows"
        return DataFrame(rows)
