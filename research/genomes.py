"""Serializable strategy genomes, compilation, and one-locus mutation."""
from dataclasses import asdict, dataclass
import hashlib
import json
import random

from my_agents.dual_worker_animal import make_agent as make_herd_agent
from my_agents.multi_worker_crop import make_agent as make_crop_agent
from my_agents.single_crop_loop import CROP_INFO


ANIMALS = ("GOOSE", "COW", "SHEEP")
CROPS = tuple(CROP_INFO)
RESERVES = tuple(range(0, 4001, 100))


@dataclass(frozen=True)
class StrategyGenome:
    kind: str
    animals: tuple[str, ...] = ()
    crop: str | None = None
    quadrants: int = 1
    operating_reserve: int = 800
    wait_days: int | None = None

    def __post_init__(self):
        if self.kind not in ("herd", "crop"):
            raise ValueError("kind must be 'herd' or 'crop'")
        if self.kind == "herd":
            if not 2 <= len(self.animals) <= 4 or any(a not in ANIMALS for a in self.animals):
                raise ValueError("herd genomes require 2-4 valid animals")
        if self.kind == "crop":
            if self.crop not in CROPS or not 1 <= self.quadrants <= 4:
                raise ValueError("crop genomes require a valid crop and 1-4 quadrants")

    @property
    def id(self):
        payload = self.to_json().encode()
        return "GEN_" + hashlib.sha256(payload).hexdigest()[:12].upper()

    @property
    def label(self):
        if self.kind == "herd":
            return "genome_" + "_".join(self.animals)
        return f"genome_{self.crop}_{self.quadrants}q_r{self.operating_reserve}_w{self.wait_days}"

    def to_json(self):
        return json.dumps(asdict(self), sort_keys=True, separators=(",", ":"))

    @classmethod
    def from_json(cls, payload):
        data = json.loads(payload)
        data["animals"] = tuple(data.get("animals", ()))
        return cls(**data)

    def compile(self):
        if self.kind == "herd":
            first, second, *extra = self.animals
            return lambda: make_herd_agent(first, animal_b=second, extra_animals=extra)
        wait = self.wait_days or CROP_INFO[self.crop]["max_yield_day"]
        return lambda: make_crop_agent(
            self.crop, wait_days=wait, target_quadrants=self.quadrants,
            operating_reserve=self.operating_reserve,
        )


def seed_genomes():
    """Parameterized equivalents of V2's scalable strategies."""
    genomes = [
        StrategyGenome("herd", animals=animals)
        for animals in (
            ("COW", "COW"), ("COW", "SHEEP"),
            ("COW", "SHEEP", "GOOSE"), ("COW", "COW", "SHEEP"),
            ("COW", "COW", "COW", "SHEEP"),
            ("COW", "COW", "SHEEP", "SHEEP"),
        )
    ]
    genomes.extend(
        StrategyGenome("crop", crop="MELON", quadrants=q, wait_days=12)
        for q in (2, 3, 4)
    )
    return genomes


def mutate_one(parent, rng):
    """Return (child, mutation_description), changing exactly one locus."""
    if parent.kind == "herd":
        animals = list(parent.animals)
        operations = ["species"]
        if len(animals) < 4:
            operations.append("add_animal")
        if len(animals) > 2:
            operations.append("remove_animal")
        operation = rng.choice(operations)
        if operation == "species":
            index = rng.randrange(len(animals))
            old = animals[index]
            animals[index] = rng.choice([animal for animal in ANIMALS if animal != old])
            description = f"animal[{index}]:{old}->{animals[index]}"
        elif operation == "add_animal":
            animal = rng.choice(ANIMALS)
            animals.append(animal)
            description = f"add_animal:{animal}"
        else:
            index = rng.randrange(len(animals))
            old = animals.pop(index)
            description = f"remove_animal[{index}]:{old}"
        return StrategyGenome("herd", animals=tuple(animals)), description

    operation = rng.choice(("crop", "quadrants", "reserve", "wait_days"))
    values = asdict(parent)
    if operation == "crop":
        old = parent.crop
        values["crop"] = rng.choice([crop for crop in CROPS if crop != old])
    elif operation == "quadrants":
        old = parent.quadrants
        values["quadrants"] = rng.choice([q for q in range(1, 5) if q != old])
    elif operation == "reserve":
        old = parent.operating_reserve
        values["operating_reserve"] = rng.choice([r for r in RESERVES if r != old])
    else:
        old = parent.wait_days or CROP_INFO[parent.crop]["max_yield_day"]
        low = CROP_INFO[parent.crop]["first_yield_day"]
        high = CROP_INFO[parent.crop]["max_yield_day"]
        choices = [day for day in range(low, high + 1) if day != old]
        if not choices:
            return mutate_one(parent, rng)
        values["wait_days"] = rng.choice(choices)
    child = StrategyGenome(**values)
    return child, f"{operation}:{old}->{getattr(child, operation if operation != 'reserve' else 'operating_reserve')}"


def generate_mutations(parents, count, seed=0):
    rng = random.Random(seed)
    known = {parent.id for parent in parents}
    generated = []
    attempts = 0
    while len(generated) < count and attempts < count * 100:
        attempts += 1
        parent = rng.choice(parents)
        child, description = mutate_one(parent, rng)
        if child.id in known:
            continue
        known.add(child.id)
        generated.append((parent, child, description))
    if len(generated) < count:
        raise ValueError(f"only generated {len(generated)} unique one-locus mutations")
    return generated
