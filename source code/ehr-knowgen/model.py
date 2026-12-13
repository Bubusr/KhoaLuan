"""EHR-KnowGen reconstruction, paper equations 1-14; see README for choices."""
import math
from typing import cast

import torch
from torch import Tensor, nn
from torch.nn import functional as F
from transformers import T5ForConditionalGeneration
from transformers.modeling_outputs import BaseModelOutput


class EHRKnowGen(nn.Module):
    def __init__(self, backbone: T5ForConditionalGeneration, n_coarse: int,
                 n_fine: int, prompt_length: int = 8, coarse_weight: float = 1.0,
                 fusion_mode: str = "legacy"):
        super().__init__()
        if min(n_coarse, n_fine, prompt_length) < 1 or coarse_weight < 0:
            raise ValueError("Positive label counts/prompt length and nonnegative loss weight required")
        self.backbone = backbone
        self.prompt_length = prompt_length
        self.coarse_weight = coarse_weight
        if fusion_mode not in ("legacy", "scale_preserving"):
            raise ValueError("Unknown fusion mode")
        self.fusion_mode = fusion_mode
        d = backbone.config.d_model
        initial = backbone.shared.weight[:prompt_length].detach().clone()
        if initial.shape[0] != prompt_length:
            raise ValueError("Prompt length exceeds vocabulary")
        self.prompts = nn.ParameterDict({
            name: nn.Parameter(initial.clone()) for name in ("notes", "events", "labs", "fine", "coarse")
        })
        self.query = nn.Linear(d, d, bias=False)
        self.key = nn.Linear(d, d, bias=False)
        self.value = nn.Linear(d, d, bias=False)
        # Conv over token positions; max-pool feature channels, preserving one score/token.
        self.conv = nn.Conv1d(n_fine, 32, kernel_size=3, padding=1)
        self.classifier = nn.Linear(d, n_coarse)
        self.norm = nn.LayerNorm(d)

    def normalize_memory(self, raw: Tensor, h: Tensor, mask: Tensor) -> Tensor:
        memory = self.norm(raw)
        if self.fusion_mode == "scale_preserving":
            # Per-patient native T5 activation scale, excluding padding. Detach the
            # reference so training cannot minimize loss through the scale estimate.
            valid = mask.unsqueeze(-1).to(torch.float32)
            square_sum = (h.float().square() * valid).sum((1, 2), keepdim=True)
            count = valid.sum((1, 2), keepdim=True) * h.shape[-1]
            scale = (square_sum / count.clamp_min(1)).sqrt().clamp_min(1e-6).detach()
            memory = memory * scale.to(memory.dtype)
        return memory

    def prompted(self, ids: Tensor, mask: Tensor, name: str) -> tuple[Tensor, Tensor]:
        embeds = self.backbone.shared(ids)
        prompt = self.prompts[name].unsqueeze(0).expand(ids.shape[0], -1, -1)
        prefix = mask.new_ones((mask.shape[0], self.prompt_length))
        return torch.cat((prompt, embeds), 1), torch.cat((prefix, mask), 1)

    def knowledge(self, tokens: dict[str, Tensor], name: str) -> Tensor:
        embeds, mask = self.prompted(tokens["input_ids"], tokens["attention_mask"], name)
        hidden = self.backbone.encoder(inputs_embeds=embeds, attention_mask=mask).last_hidden_state
        # Pool disease-name tokens only; soft prompts influence them through self-attention.
        hidden = hidden[:, self.prompt_length:]
        weights = tokens["attention_mask"].unsqueeze(-1)
        return (hidden * weights).sum(1) / weights.sum(1).clamp_min(1)

    def encode(self, modalities: dict[str, dict[str, Tensor]], fine: dict[str, Tensor],
               coarse: dict[str, Tensor]) -> tuple[Tensor, Tensor, Tensor, Tensor]:
        parts, masks = [], []
        for name in ("notes", "events", "labs"):
            emb, mask = self.prompted(ids=modalities[name]["input_ids"], mask=modalities[name]["attention_mask"], name=name)
            parts.append(emb)
            masks.append(mask)
        mask = torch.cat(masks, 1)
        h = self.backbone.encoder(inputs_embeds=torch.cat(parts, 1),
                                  attention_mask=mask).last_hidden_state
        ef, ec = self.knowledge(fine, "fine"), self.knowledge(coarse, "coarse")
        similarity = self.key(h) @ self.query(ef).T / math.sqrt(h.shape[-1])
        similarity = similarity * mask.unsqueeze(-1)
        scores = F.relu(self.conv(similarity.transpose(1, 2))).amax(dim=1)
        scores = scores.masked_fill(~mask.bool(), torch.finfo(scores.dtype).min)
        alpha = scores.softmax(dim=1)
        hf = self.value(h) * (1 + alpha.unsqueeze(-1))
        pooled = (hf * mask.unsqueeze(-1)).sum(1) / mask.sum(1, keepdim=True)
        coarse_logits = self.classifier(pooled)
        hc = ec.unsqueeze(0) * (1 + coarse_logits.sigmoid().unsqueeze(-1))
        memory = self.normalize_memory(torch.cat((h, hf, hc), 1), h, mask)
        memory_mask = torch.cat((mask, mask, mask.new_ones((h.shape[0], ec.shape[0]))), 1)
        return memory, memory_mask, coarse_logits, alpha

    def forward(self, modalities: dict[str, dict[str, Tensor]], fine: dict[str, Tensor],
                coarse: dict[str, Tensor], labels: Tensor, coarse_targets: Tensor):
        memory, mask, logits, alpha = self.encode(modalities, fine, coarse)
        output = self.backbone(encoder_outputs=BaseModelOutput(
            last_hidden_state=cast(torch.FloatTensor, memory)),
                               attention_mask=mask, labels=labels)
        coarse_loss = F.binary_cross_entropy_with_logits(logits, coarse_targets)
        return {"loss": output.loss + self.coarse_weight * coarse_loss,
                "generation_loss": output.loss, "coarse_loss": coarse_loss,
                "coarse_logits": logits, "attention": alpha}

    @torch.no_grad()
    def generate(self, modalities, fine, coarse, **kwargs):
        memory, mask, _, _ = self.encode(modalities, fine, coarse)
        return self.backbone.generate(encoder_outputs=BaseModelOutput(last_hidden_state=memory),
                                      attention_mask=mask, **kwargs)
