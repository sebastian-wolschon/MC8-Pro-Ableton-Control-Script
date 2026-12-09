def create_mappings(control_surface):

    return {
        # Live's own Transport component stays in the component map but is no
        # longer mapped: Arrangement_Transport below takes switches E and F so
        # that Stop rewinds and Pause can hold the position, and H record-arms
        # whatever track is selected.
        "Arrangement_Transport": {
            'play_button': "switch_e",
            'stop_button': "switch_f",
            'pause_button': "switch_a",
            'metronome_button': "switch_b",
            'prev_track_button': "switch_c",
            'next_track_button': "switch_d",
            'arm_button': "switch_h",
        },
        "Recording": {
            'arrangement_record_button': "switch_g"
        },

        "Session": {
            # A 2D list creates a 2-row x 3-column Session Ring
            "clip_launch_buttons": "clip_launch_matrix"
        },
    }