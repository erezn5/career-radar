from careerradar.domain import Provider
from careerradar.providers.ashby import AshbyAdapter
from careerradar.providers.common import Adapter
from careerradar.providers.greenhouse import GreenhouseAdapter
from careerradar.providers.lever import LeverAdapter

ADAPTERS: dict[Provider, Adapter] = {
    Provider.GREENHOUSE: GreenhouseAdapter(),
    Provider.LEVER: LeverAdapter(),
    Provider.ASHBY: AshbyAdapter(),
}
