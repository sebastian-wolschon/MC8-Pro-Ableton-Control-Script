from ableton.v3.control_surface.mode import EnablingAddLayerMode, ModesComponent, CallFunctionMode
from ableton.v3.control_surface import Layer

def create_matrix_modes(control_surface, session, session_navigation, slot_focus):

    MANAGED_COMPONENTS = ("Session", "Session_Navigation", "Transport", "Recording", "Slot_Focus", "Arrangement_Transport")  # whatever you actually built/care about

    modes = ModesComponent(name="Matrix_Modes")
    
    modes.add_mode("launch", [
        EnablingAddLayerMode(component=session, layer=Layer(
            clip_launch_buttons="clip_launch_matrix",
            scene_0_launch_button="long_switch_p",
            scene_1_launch_button="long_switch_l",
        )),
        EnablingAddLayerMode(component=session_navigation, layer=Layer(
            page_up_button="switch_p",
            page_down_button="switch_l",
            page_left_button="double_switch_p",
            page_right_button="double_switch_l",    
        )),
    ])

    modes.add_mode("focus", [
        EnablingAddLayerMode(component=slot_focus, layer=Layer(
            launch_button="switch_m",
            stop_button= "switch_n",
            record_button="switch_o",
            exit_focus_button="switch_p",
            exit_focus_with_copy_button="long_switch_p",
            chain_switches="chain_selector_matrix",
            )),
            CallFunctionMode(on_enter_fn=lambda: session.set_enabled(False),
                    on_exit_fn=lambda: session.set_enabled(True)),
            CallFunctionMode(on_enter_fn=slot_focus.set_static_labels_deferred),
    ])

    modes.add_mode("null", [
        CallFunctionMode(
        on_enter_fn=lambda: _disable_all(),
        on_exit_fn=lambda: _enable_all(),
        ),
    ])

    def _disable_all():
        for name in MANAGED_COMPONENTS:
            control_surface.component_map[name].set_enabled(False)

    def _enable_all():
        for name in MANAGED_COMPONENTS:
            control_surface.component_map[name].set_enabled(True)

    modes.selected_mode = "launch"
    return modes