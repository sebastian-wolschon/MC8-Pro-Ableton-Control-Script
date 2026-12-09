# specification.py
from ableton.v3.control_surface import ControlSurfaceSpecification
from ableton.v3.control_surface.components import TransportComponent
from ableton.v3.control_surface.mode import ModesComponent

from .components.session import SessionComponent
from .components.session_navigation import SessionNavigationComponent
from .components.arrangement_transport import ArrangementTransportComponent

from .mappings import create_mappings

import logging
log = logging.getLogger(__name__)

from .elements import MC8ProElements

class MC8ProControlSurfaceSpec(ControlSurfaceSpecification):
    elements_type = MC8ProElements
    create_mappings_function = create_mappings

    num_tracks = 3
    num_scenes = 2

    component_map = {
        "Session": SessionComponent,
        "Session_Navigation": SessionNavigationComponent,
        "Matrix_Modes": ModesComponent,
        "Transport": TransportComponent,
        "Arrangement_Transport": ArrangementTransportComponent,
    # + only what else you actually map
    }

