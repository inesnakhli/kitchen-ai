import hashlib
from dataclasses import asdict, dataclass, field


@dataclass
class Recipe:
    title: str
    ingredients: list[str]
    directions: list[str]
    source: str = ""
    id: str = field(default="")

    def __post_init__(self) -> None:
        if not self.id:
            key = (self.title.strip().lower() + "|" + "|".join(self.ingredients)).encode()
            self.id = hashlib.sha1(key).hexdigest()[:12]

    def embedding_text(self) -> str:
        """What gets embedded: title + ingredients carry most of the meaning for 'what can I cook with X'."""
        steps = " ".join(self.directions)[:300]
        return f"{self.title}. Ingredients: {', '.join(self.ingredients)}. {steps}"

    def to_dict(self) -> dict:
        return asdict(self)
