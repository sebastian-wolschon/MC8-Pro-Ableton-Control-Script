import logging
from .mc8_colors import MC8_COLOR_TABLE as ABLETON_TO_MC8_SYSEX

log = logging.getLogger(__name__)



class SysExMessenger:
    ACK_CODES = {
        0x00: "SUCCESS",
        0x01: "WRONG MODEL ID",
        0x02: "WRONG CHECKSUM",
        0x03: "WRONG PAYLOAD SIZE",
    }

    SYSEX_HEADER = [
        0xF0,  # SysEx Start
        0x00,  # Manufacturer ID 1
        0x21,  # Manufacturer ID 2
        0x24,  # Manufacturer ID 3
        0x08,  # Device Model ID
        0x00,  # Ignore
        0x70,  # Opcode 1
    ]

    OPCODES = {
        "send_short_name": 0x01,
        "send_toggle_name": 0x02,
        "send_long_name": 0x03,
        "send_message": 0x04,
        "send_other_data": 0x05,
        "send_bank_name": 0x10,
         "bank_state_changed": 0x11
    }

    IGNORE_BYTE = 0x7F

    MC8_WHITE = 0x30  # 48
    MC8_BLACK = 0x31  # 49

    def __init__(self, send_midi_callback, matrix_modes=None):
        self._send_midi = send_midi_callback
        self._matrix_modes = matrix_modes
        self._transaction_id = 0


    def set_matrix_modes(self, matrix_modes):
        self._matrix_modes = matrix_modes

    @staticmethod
    def _calculate_checksum(sysex_bytes):
        """Calculates 7-bit XOR checksum over the provided byte sequence."""
        c_sum = sysex_bytes[0]
        for byte in sysex_bytes[1:]:
            c_sum ^= byte
        return c_sum & 0x7F

    def _next_transaction_id(self):
        """Increments and returns the transaction ID (0-127 MIDI legal limit)."""
        self._transaction_id = (self._transaction_id + 1) & 0x7F
        return self._transaction_id

    def _send_packet(self, opcode_name, button_index, payload=None):
        """
        DRY helper to frame, checksum, and transmit SysEx messages to hardware.
        """
        opcode = self.OPCODES[opcode_name]
        transaction_id = self._next_transaction_id()

        # Construct standard header & metadata fields
        sysex_bytes = [
            *self.SYSEX_HEADER,
            opcode,
            button_index & 0x7F,
            0x00, 0x00, 0x00, 0x00,  # Opcodes 4-7
            transaction_id,
            0x00, 0x00,              # Reserved / Ignore
        ]

        # Append optional payload if present
        if payload:
            sysex_bytes.extend(payload)

        # Calculate checksum and finalize packet
        checksum = self._calculate_checksum(sysex_bytes)
        sysex_bytes.extend([checksum, 0xF7])

        # Transmit
        self._send_midi(tuple(sysex_bytes))

    def send_name_sysex(self, button_index, name_str):
        """Pads string to 32 ASCII bytes and sends as short name SysEx packet."""
        # Force string to exactly 32 space-padded ASCII characters
        padded_name = name_str[:32].ljust(32, " ")
        ascii_payload = [ord(char) & 0x7F for char in padded_name]

        self._send_packet("send_short_name", button_index, ascii_payload)

    def send_toggle_name_sysex(self, button_index, name_str):
        """Pads string to 32 ASCII bytes and sends as the toggle (position 2) name."""
        padded_name = name_str[:32].ljust(32, " ")
        ascii_payload = [ord(char) & 0x7F for char in padded_name]

        self._send_packet("send_toggle_name", button_index, ascii_payload)

    def send_bank_sysex(self, button_index, name_str):
        """Pads string to 32 ASCII bytes and sends as short name SysEx packet."""
        # Force string to exactly 32 space-padded ASCII characters
        padded_name = name_str[:32].ljust(32, " ")
        ascii_payload = [ord(char) & 0x7F for char in padded_name]

        self._send_packet("send_bank_name", button_index, ascii_payload)

    def send_long_name_sysex(self, button_index, name_str):
        """Pads string to 32 ASCII bytes and sends as the long (second line) name."""
        padded_name = name_str[:32].ljust(32, " ")
        ascii_payload = [ord(char) & 0x7F for char in padded_name]

        self._send_packet("send_long_name", button_index, ascii_payload)

    def send_led_sysex(self, button_index, color):
        """Constructs and sends preset LED/Color configurations."""

        full_color, dim_color, _ = ABLETON_TO_MC8_SYSEX[color]

        payload = [
            0x01,  # Preset Toggle: 7F = ON, 00 = OFF, Other = IGNORE
            0x01,  # Preset Blink: 7F = ON, 00 = OFF, Other = IGNORE
            0x01,  # Preset Message Scroll Mode: 7F = ON, 00 = OFF, Other = IGNORE
            0x7F,  # Preset Global Toggle Group
            dim_color,        # Pos 1 LED Color
            full_color,       # Pos 2 LED Color
            self.IGNORE_BYTE, # Shift LED Color
            self.IGNORE_BYTE, # Pos 1 Text Color
            self.IGNORE_BYTE, # Pos 2 Text Color
            self.IGNORE_BYTE, # Shift Text Color
            self.IGNORE_BYTE, # Pos 1 Background Color
            self.IGNORE_BYTE, # Pos 2 Background Color
            self.IGNORE_BYTE  # Shift Background Color
        ]

        self._send_packet("send_other_data", button_index, payload)

    def send_background_sysex(self, button_index, color):
        """Constructs and sends preset background and text color configurations."""
        full_color, dim_color, white_text = ABLETON_TO_MC8_SYSEX[color]
        full_text = self.MC8_WHITE if white_text else self.MC8_BLACK
        dim_text = self.MC8_WHITE  # dim = hatch with black, so white always reads best

        payload = [
            0x01,  # Preset Toggle: 7F = ON, 00 = OFF, Other = IGNORE
            0x01,  # Preset Blink: 7F = ON, 00 = OFF, Other = IGNORE
            0x01,  # Preset Message Scroll Mode: 7F = ON, 00 = OFF, Other = IGNORE
            0x7F,  # Preset Global Toggle Group
            self.IGNORE_BYTE,  # Pos 1 LED Color
            self.IGNORE_BYTE,  # Pos 2 LED Color
            self.IGNORE_BYTE,  # Shift LED Color
            dim_text,          # Pos 1 Text Color
            full_text,         # Pos 2 Text Color
            self.IGNORE_BYTE,  # Shift Text Color
            dim_color,         # Pos 1 Background Color
            full_color,        # Pos 2 Background Color
            self.IGNORE_BYTE,  # Shift Background Color
        ]

        self._send_packet("send_other_data", button_index, payload)

    def parse_incoming_sysex(self, midi_bytes):
        """
        Validates the structure, verifies checksum, 
        and logs error codes sent back from the hardware.
        """
        if midi_bytes[0] == 0x05:
            entered = bool(midi_bytes[1])  # payload byte, just before checksum + 0xF7
            if entered:
                self._matrix_modes.pop_mode("null")
            else:
                self._matrix_modes.push_mode("null")

        # Minimum valid packet length (18 bytes)
        if len(midi_bytes) < 18:
            return

        # Header check: SYSEX_HEADER + expected Opcode 2 (0x7F)
        expected_header = self.SYSEX_HEADER + [0x7F]
        if list(midi_bytes[:7]) + [midi_bytes[7]] != expected_header:
            return

        # Checksum Verification (evaluates bytes 0 through len-2)
        body_to_verify = list(midi_bytes[:-2])
        calculated_cs = self._calculate_checksum(body_to_verify)
        received_cs = midi_bytes[16]

        if calculated_cs != received_cs:
            log.error(
                f"[SysEx Error] Inbound package failed checksum verification! "
                f"Expected: {calculated_cs}, Received: {received_cs}"
            )
            return

        ack_code = midi_bytes[8]
        transaction_id = midi_bytes[13]
        ack_status = self.ACK_CODES.get(ack_code, f"UNKNOWN ERROR CODE ({hex(ack_code)})")

        if ack_code != 0x00:
            log.error(f"[Hardware Alert] Transaction ID {transaction_id} reported error: {ack_status}")
