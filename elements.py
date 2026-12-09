# elements.py
from ableton.v3.control_surface import ElementsBase, MIDI_NOTE_TYPE, MIDI_CC_TYPE
from ableton.v3.control_surface.elements import ButtonElement, ButtonMatrixElement, SysexElement

import string, logging
log = logging.getLogger(__name__)

class MC8ProElements(ElementsBase):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)

        self._sysex_messenger = None
        self._mc8_buttons = []

        _button_dict= {
            # Page 1
            "switch_e":59,  "switch_f":60,    "switch_g":61,  "switch_h":62,
            "switch_a":55,  "switch_b":56,    "switch_c":57,  "switch_d":58,    

            # Page 2
            "switch_m":67,  "switch_n":68,    "switch_o":69,  "switch_p":70,  
            "switch_i":63,  "switch_j":64,    "switch_k":65,  "switch_l":66,    
  
            # Page 3
            # "switch_i": 71, "switch_j": 72, "switch_k": 73, "switch_l": 74,
            # "switch_m": 75, "switch_n": 76, "switch_o": 77, "switch_p": 78,

            #Modifiers
            "double_switch_p":79,
            "double_switch_l":80,
            "long_switch_p": 81,
            "long_switch_l": 82
        }

        for index ,(name, cc) in enumerate(_button_dict.items()):
                    self._mc8_buttons.append(self.add_mc8_button(name,cc))

        matrix = ButtonMatrixElement(
            name="clip_launch_matrix",
            rows=[
                [self.switch_m, self.switch_n, self.switch_o], # Scene 1
                [self.switch_i, self.switch_j, self.switch_k]  # Scene 2
            ]
        )

        chain_row = ButtonMatrixElement(
            name="chain_selector_matrix",
            rows=[
                [self.switch_i, self.switch_j, self.switch_k, self.switch_l]
            ]
        )

        self.add_element("clip_launch_matrix", lambda *a, **k: matrix)
        self.add_element("chain_selector_matrix", lambda *a, **k: chain_row)

        self.add_element("sysex_response", MC8SysexResponseElement)

    def add_mc8_button(self, name, identifier, channel=0):
        """Registers the custom Morningstar button via v3 framework."""
        
        self.add_element(
            name, 
            MC8ProButtonElement, 
            identifier=identifier,
            channel=channel,
            msg_type=MIDI_CC_TYPE,
            is_momentary=True,
            sysex_messenger=self._sysex_messenger,
        )

        element = getattr(self, self._create_attribute_name(name))
        return element

    def set_sysex_messenger(self, messenger):
        self._sysex_messenger = messenger
        for button in self._mc8_buttons:
            button._sysex_messenger = messenger
        self.sysex_response._sysex_messenger = messenger 


class MC8ProButtonElement(ButtonElement):
    def __init__(self, sysex_messenger=None, *a, **k):
        super().__init__(*a, **k)
        self._sysex_messenger = sysex_messenger
        self._suppress_set_light = False

        # Debounce
        self._last_led_value = None
        self._last_name = None
        self._last_color = None
        self._last_led_color = None
        self._last_toggle_name = None
        self._last_long_name = None

        self.preset_id = None
        element_name = self.name.lower() if self.name else ""
        
        if "_" in element_name:
            suffix = element_name.split("_")[-1]
            if len(suffix) == 1 and suffix in string.ascii_lowercase:
                self.preset_id = ord(suffix) - ord('a')

    def suppress_set_light(self, suppress=True):
        self._suppress_set_light = suppress

    def set_light(self, *a, **k):
        if self._suppress_set_light:
            return
        super().set_light(*a, **k)

    def set_display_name(self, name_str):
        if name_str == self._last_name:
            return
        self._last_name = name_str
        if self._sysex_messenger is not None:
            self._sysex_messenger.send_name_sysex(self.preset_id, name_str)

    def set_background_color(self, color_value):
        if color_value == self._last_color:
            return
        self._last_color = color_value
        if self._sysex_messenger is not None:
            self._sysex_messenger.send_background_sysex(self.preset_id, color_value)

    def set_long_name(self, name_str):
        """Second display line; nothing in this script wrote it before."""
        if name_str == self._last_long_name:
            return
        self._last_long_name = name_str
        if self._sysex_messenger is not None:
            self._sysex_messenger.send_long_name_sysex(self.preset_id, name_str)

    def set_toggle_name(self, name_str):
        """Position 2 text: what the pedal shows while Live holds the switch lit."""
        if name_str == self._last_toggle_name:
            return
        self._last_toggle_name = name_str
        if self._sysex_messenger is not None:
            self._sysex_messenger.send_toggle_name_sysex(self.preset_id, name_str)

    def set_led_color(self, color_value):
        """Strip colour: dim in position 1, solid in position 2. Not in the bank for A-D/H."""
        if color_value == self._last_led_color:
            return
        self._last_led_color = color_value
        if self._sysex_messenger is not None:
            self._sysex_messenger.send_led_sysex(self.preset_id, color_value)

    def _do_send_value(self, *a, **k):

        realtime_value = a[0] if a else 0
        if realtime_value == self._last_led_value:
            return
        
        target_cc = 2 if bool(realtime_value) else 3
        channel = self.message_channel()
        status_byte = 0xB0 | channel

        # 1. Climb the tree to find the root script
        parent_script = getattr(self, 'canonical_parent', None)
        if parent_script and not hasattr(parent_script, 'send_morningstar_midi'):
            parent_script = getattr(parent_script, 'canonical_parent', None)

        # 2. THE FIX: Safely guard against teardown events where parent becomes None
        if parent_script is not None and hasattr(parent_script, 'send_morningstar_midi'):

            parent_script.send_morningstar_midi(status_byte, target_cc, self.preset_id)
        else:
            # If the element is currently being destroyed/rebuilt, drop the message safely.
            pass

class MC8SysexResponseElement(SysexElement):
    def __init__(self, *a, **k):
        # Pass header prefix pattern (F0 00 21 24 08 ... 70 7F)
        super().__init__(
            sysex_identifier=(0xF0, 0x00, 0x21, 0x24, 0x08),
            *a,
            **k
        )
        self._sysex_messenger = None

    def receive_value(self, value):
        super().receive_value(value)
        if self._sysex_messenger is not None:
            self._sysex_messenger.parse_incoming_sysex(value)

    
    
    