"""Transport safety budget; never a semantic truncation or completion rule."""
import json


class RequestBudgetExceeded(Exception):
    def __init__(self, receipt):
        super().__init__('third-stage request exceeds local character budget')
        self.receipt = receipt


def inspect_packet(packet, limit=60000):
    size=lambda value: len(json.dumps(value,ensure_ascii=False))
    return dict(user_characters=size(packet),limit_characters=limit,
                task_count=len(packet.get('tasks',{})),
                field_characters={k:size(v) for k,v in packet.items()},
                status='ready' if size(packet)<=limit else 'deferred_input_budget',
                units='serialized_unicode_characters_not_tokens',
                semantic_completion=False)
