"""Calculation services (v4 §8.3, §9.4; ADR-0021): independent, versioned and tested engineering methods with a
documented method, inputs and outputs with units, and a range of validity. A caller (a check or, later, a rule)
names a service by ``id@version`` and records it with the result; a method change is a new version.

A service never extrapolates: inputs outside its validity raise ``OutsideValidity``, and the caller reports the
case as not checked instead of passing it."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any


class OutsideValidity(ValueError):
    """The inputs are outside the range the method is valid for."""


@dataclass(frozen=True)
class Service:
    id: str
    version: str
    title: str
    method: str  # the equations and assumptions, in words
    validity: str
    inputs: Mapping[str, str]  # name -> unit
    outputs: Mapping[str, str]
    function: Callable[..., dict[str, Any]]
    approved: bool = False  # by the engineering owner (Appendix C.6); none is yet

    @property
    def ref(self) -> str:
        return f"{self.id}@{self.version}"

    def __call__(self, **inputs: Any) -> dict[str, Any]:
        missing = sorted(set(self.inputs) - set(inputs))
        unknown = sorted(set(inputs) - set(self.inputs))
        if missing or unknown:
            raise TypeError(f"{self.ref}: missing inputs {missing}, unknown inputs {unknown}")
        return self.function(**inputs)
