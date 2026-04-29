from dataclasses import dataclass


@dataclass(slots=True)
class Skill:
    name: str
    description: str
    path: str
    always: bool = False

