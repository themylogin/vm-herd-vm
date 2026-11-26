from collections.abc import Hashable
from typing import Annotated, Any, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field
import yaml


class UniqueKeyLoader(yaml.SafeLoader):
    def construct_mapping(self, node: yaml.MappingNode, deep: bool = False) -> dict[Hashable, Any]:
        seen = set()
        for key_node, _ in node.value:
            key = self.construct_object(key_node, deep=deep)
            if key in seen:
                raise yaml.constructor.ConstructorError(None, None, f"duplicate key {key!r}", key_node.start_mark)
            seen.add(key)
        return super().construct_mapping(node, deep)


def absolute(path: str) -> str:
    if not path.startswith("/"):
        raise ValueError("must be an absolute path")
    return path


AbsolutePath = Annotated[str, AfterValidator(absolute)]


class VirtualBoxConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider: Literal["virtualbox"]
    directory: AbsolutePath
    templates: AbsolutePath


class DhcpdConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider: Literal["dhcpd"]
    host: str = Field(min_length=1)
    path: AbsolutePath


class Config(BaseModel):
    model_config = ConfigDict(extra="forbid")

    vm: VirtualBoxConfig
    ip: DhcpdConfig


def load_config(path: str) -> Config:
    with open(path) as file:
        return Config.model_validate(yaml.load(file, UniqueKeyLoader))
