from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, model_validator


Code = Annotated[str, Field(pattern=r"^[A-Z][A-Z0-9-]{0,19}$")]


class Reservation(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    code: Code
    antenna: int = Field(ge=1, le=64)
    start_min: int = Field(ge=0, lt=1440)
    end_min: int = Field(ge=1, le=1440)
    low_khz: int = Field(ge=1, lt=50_000)
    high_khz: int = Field(ge=2, le=50_000)

    @model_validator(mode="after")
    def nonempty(self):
        if self.start_min >= self.end_min or self.low_khz >= self.high_khz:
            raise ValueError("观测时间和带宽都必须为正")
        return self


class Request(Reservation):
    priority: int = Field(ge=0, le=100)


class Payload(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    fixed: list[Reservation] = Field(max_length=200)
    requests: list[Request] = Field(min_length=1, max_length=200)

    @model_validator(mode="after")
    def unique_codes(self):
        codes = [record.code for record in [*self.fixed, *self.requests]]
        if len(set(codes)) != len(codes):
            raise ValueError("观测编号必须唯一")
        return self
