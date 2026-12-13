from lfx.custom.custom_component.component import Component
from lfx.inputs.inputs import IntInput, MessageTextInput, SecretStrInput
from lfx.schema.dataframe import DataFrame
from lfx.schema.message import Message
from lfx.template.field.base import Output

from lfx_wikivectors import client


class WikiVectorsTablesComponent(Component):
    display_name = "WikiVectors Tables"
    description = (
        "Get structured data tables from a Wikipedia page (rankings, climate, election counts, lists), "
        "cited to the exact revision. Outputs text and a table."
    )
    documentation = "https://wikivectors.com/docs/frameworks#langflow"
    icon = "BookOpenText"
    name = "WikiVectorsTables"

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
            info="A Wikipedia page title, such as List of tallest buildings or Tokyo.",
            tool_mode=True,
            required=True,
        ),
        IntInput(
            name="table",
            display_name="Table Number",
            info="Which table to return (1 for the first table). 0 = all tables.",
            value=0,
            advanced=True,
        ),
        IntInput(
            name="max_rows",
            display_name="Max Text Rows",
            info="Maximum rows per table shown in the Text output (1-500). The Table output holds all rows.",
            value=20,
            advanced=True,
        ),
    ]

    outputs = [
        Output(display_name="Text", name="text", method="get_wikipedia_tables"),
        Output(display_name="Table", name="dataframe", method="tables_dataframe", tool_mode=False),
    ]

    def _run(self) -> dict:
        table_num = self.table if self.table is not None else 0
        args = (self.title or "", int(table_num))
        cached = getattr(self, "_wv_cache", None)
        if cached is None or cached[0] != args:
            data = client.tables(self.api_key, args[0], table=args[1])
            self._wv_cache = (args, data)
            return data
        return cached[1]

    def get_wikipedia_tables(self) -> Message:
        try:
            text = client.format_tables(self._run(), max_rows=self.max_rows or 20)
        except client.WikiVectorsError as e:
            text = f"WikiVectors error ({e.code}): {e}"
        self.status = text[:500]
        return Message(text=text)

    def tables_dataframe(self) -> DataFrame:
        try:
            rows = client.table_rows(self._run())
        except client.WikiVectorsError as e:
            rows = [{"error": f"{e.code}: {e}"}]
        self.status = f"{len(rows)} rows"
        return DataFrame(rows)
