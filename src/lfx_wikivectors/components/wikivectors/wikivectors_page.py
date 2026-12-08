from lfx.custom.custom_component.component import Component
from lfx.inputs.inputs import BoolInput, MessageTextInput, SecretStrInput
from lfx.schema.message import Message
from lfx.template.field.base import Output

from lfx_wikivectors import client


class WikiVectorsPageComponent(Component):
    display_name = "WikiVectors Page"
    description = (
        "Get one Wikipedia page as clean text: the lead, or the whole page by section. "
        "Follows redirects. Includes the page link, revision and license."
    )
    documentation = "https://wikivectors.com/docs/frameworks#langflow"
    icon = "BookOpenText"
    name = "WikiVectorsPage"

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
            info="A Wikipedia page title, such as Ada Lovelace.",
            tool_mode=True,
            required=True,
        ),
        BoolInput(
            name="full",
            display_name="Whole Page",
            info="On: every paragraph, by section. Off: just the lead.",
            value=False,
            advanced=True,
        ),
    ]

    outputs = [Output(display_name="Page", name="page", method="get_wikipedia_page")]

    def get_wikipedia_page(self) -> Message:
        try:
            text = client.format_page(client.page(self.api_key, self.title or "", full=bool(self.full)))
        except client.WikiVectorsError as e:
            text = f"WikiVectors error ({e.code}): {e}"
        self.status = text[:500]
        return Message(text=text)
