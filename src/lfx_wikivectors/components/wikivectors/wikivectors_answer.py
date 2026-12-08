from lfx.custom.custom_component.component import Component
from lfx.inputs.inputs import MessageTextInput, SecretStrInput
from lfx.schema.message import Message
from lfx.template.field.base import Output

from lfx_wikivectors import client


class WikiVectorsAnswerComponent(Component):
    display_name = "WikiVectors Answer"
    description = (
        "A short answer from current English Wikipedia, citing the paragraphs it used. "
        'Says "No answer" instead of guessing.'
    )
    documentation = "https://wikivectors.com/docs/frameworks#langflow"
    icon = "BookOpenText"
    name = "WikiVectorsAnswer"

    inputs = [
        SecretStrInput(
            name="api_key",
            display_name="WikiVectors API Key",
            required=True,
            info="Your key from https://wikivectors.com (starts with wv_live_).",
        ),
        MessageTextInput(
            name="query",
            display_name="Question",
            info="A factual question in plain English.",
            tool_mode=True,
            required=True,
        ),
    ]

    outputs = [Output(display_name="Answer", name="answer", method="answer_from_wikipedia")]

    def answer_from_wikipedia(self) -> Message:
        try:
            text = client.format_answer(client.answer(self.api_key, self.query or ""))
        except client.WikiVectorsError as e:
            text = f"WikiVectors error ({e.code}): {e}"
        self.status = text
        return Message(text=text)
