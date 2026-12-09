# components/arrangement_transport.py
"""
Arrangement-mode transport and track selection for page 1 of the MC8 PRO.

Live has no "pause" command: Stop keeps the song position unless the
"Stop Button Sets Song Location to Start" preference is on. So Pause is
song.stop() and Stop is song.stop() + rewind to the start of the song.
"""

from ableton.v3.control_surface import Component
from ableton.v3.control_surface.controls import ButtonControl
from ableton.v3.base import task
from ableton.v3.live import liveobj_valid

try:
    from ableton.v3.live import liveobj_changed
except ImportError:  # older or leaner builds
    def liveobj_changed(first, second):
        return first is not second

import logging
log = logging.getLogger(__name__)

# Ableton colour indices, translated by mc8_colors.MC8_COLOR_TABLE
GREEN = 5      # #1AFF2F
BLUE = 8       # #8BC5FF
RED = 14       # #FF3636
GOLD = 59      # #DBC300
GRAY = 27      # #D0D0D0
MAX_COLOR_INDEX = 69

ICON_PLAY = "\\r"
ICON_STOP = "\\s"

# The selected-track notification is not delivered reliably, so the track this
# component follows is polled instead. 0.15 s is imperceptible on a switch.
POLL_SECONDS = 0.15

class ArrangementTransportComponent(Component):
    """Play, pause, stop, click, record-arm and track selection (page 1)."""

    play_button = ButtonControl(color=None)
    pause_button = ButtonControl(color=None)
    stop_button = ButtonControl(color=None)
    metronome_button = ButtonControl(color=None)
    prev_track_button = ButtonControl(color=None)
    next_track_button = ButtonControl(color=None)
    arm_button = ButtonControl(color=None)

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self._listeners_added = False
        self._arm_slot = None
        self._running = False
        self._poll_started = False
        self._seen = (None, None, None)  # track, armed, colour
        self._write_errors = set()

    # ---- lifecycle ----

    def enable(self):
        super().enable()
        log.warning("MC8 Pro: arrangement transport enabled")
        self._ensure_running()
        self._tasks.add(task.sequence(task.wait(0), task.run(self.refresh)))
        # Elements are attached while the script is still building; try again so
        # the labels land even if the first pass found no control element yet.
        self._tasks.add(task.sequence(task.wait(0.5), task.run(self.refresh)))

    def _ensure_running(self):
        """Start the observers and the follow-poll.

        Called from enable() and from every press handler: nothing here depends on
        Live having called enable() on this component, because a press is proof
        the component is live.
        """
        if not self._running:
            self._running = True
            log.warning("MC8 Pro: arrangement transport observers and poll started")
        self._add_song_listeners()
        if not self._poll_started:
            self._poll_started = True
            self._tasks.add(task.sequence(task.wait(POLL_SECONDS), task.run(self._poll)))

    def _poll(self):
        """Follow the selection and its arm state without relying on notifications.

        The selected-track observer never fires here (Live logs nothing, the
        callback is simply not called), so the state that decides what the ARM
        switch shows is read on a short timer instead.
        """
        try:
            track, armed, color = self._selection_state()
            seen_track, seen_arm, seen_color = self._seen
            moved = (
                track is None
                or seen_track is None
                or liveobj_changed(seen_track, track)
                or armed != seen_arm
                or color != seen_color
            )
            if moved:
                self._sync_selection()
        except Exception as error:
            key = ("poll", str(error))
            if key not in self._write_errors:
                self._write_errors.add(key)
                log.warning("MC8 Pro: following the selected track failed (%s)" % error)
        finally:
            self._tasks.add(task.sequence(task.wait(POLL_SECONDS), task.run(self._poll)))

    def _sync_selection(self):
        """Re-read everything that depends on which track is selected."""
        track, armed, color = self._selection_state()
        self._seen = (track, armed, color)
        self._observe_track()
        self._update_selection_labels()
        self._update_arm_feedback()

    def _selection_state(self):
        track = self._selected_track()
        if track is None:
            return None, False, GRAY
        try:
            return track, bool(getattr(track, "arm", False)), int(track.color_index)
        except Exception:
            return track, False, GRAY

    def disconnect(self):
        if self._arm_slot is not None:
            self._arm_slot.disconnect()
            self._arm_slot = None
        super().disconnect()

    def _add_song_listeners(self):
        if self._listeners_added:
            return
        song = self._live_song()
        if song is None:
            return
        for subject, callback, prop in (
            (song, self._on_playing_changed, "is_playing"),
            (song, self._on_metronome_changed, "metronome"),
            (song.view, self._on_selected_track_changed, "selected_track"),
        ):
            try:
                self.register_slot(subject, callback, prop)
            except Exception:
                log.warning("MC8 Pro: cannot observe %s; that switch will not refresh by itself" % prop)
        self._listeners_added = True
        self._observe_track()

    def _live_song(self):
        """The song object, falling back to the script above this component."""
        song = getattr(self, "song", None)
        if song is not None and liveobj_valid(song):
            return song
        parent = getattr(self, "canonical_parent", None)
        while parent is not None:
            candidate = getattr(parent, "song", None)
            if candidate is not None and liveobj_valid(candidate):
                return candidate
            parent = getattr(parent, "canonical_parent", None)
        return None

    def refresh(self):
        """Redraw everything on the switches of this component."""
        self._ensure_running()
        self.set_static_labels()
        self._update_play_feedback()
        self._update_metronome_feedback()
        self._sync_selection()

    def set_static_labels(self):
        self._label(self.play_button, ICON_PLAY, GREEN, "PLAY")
        self._label(self.pause_button, "PAUSE", GOLD, "HOLD POS")
        self._label(self.stop_button, ICON_STOP, RED, "STOP 1:1")
        self._label(self.metronome_button, "METRO", BLUE, "CLICK")
        self._label(self.arm_button, "ARM", GRAY, "ARM TRACK")

    # ---- transport ----

    def _song_action(self, *names):
        """Live renamed these: 12.4 has start_playing/stop_playing/continue_playing,
        older versions have play/stop/continue_play. Use whichever exists."""
        song = self._live_song()
        if song is None:
            return False
        for name in names:
            action = getattr(song, name, None)
            if callable(action):
                action()
                return True
        log.warning("MC8 Pro: song has none of %s, nothing happened" % (names,))
        return False

    @play_button.pressed
    def play_button(self, _):
        self._ensure_running()
        song = self._live_song()
        if song is None or song.is_playing:
            return
        self._song_action("continue_playing", "continue_play")

    @pause_button.pressed
    def pause_button(self, _):
        self._ensure_running()
        song = self._live_song()
        if song is not None and song.is_playing:
            self._song_action("stop_playing", "stop")

    @stop_button.pressed
    def stop_button(self, _):
        self._ensure_running()
        song = self._live_song()
        if song is None:
            return
        self._song_action("stop_playing", "stop")
        self._rewind(song)

    def _rewind(self, song):
        try:
            song.current_song_time = 0.0
        except Exception:
            log.warning("MC8 Pro: could not move the playback position to the start")

    @metronome_button.pressed
    def metronome_button(self, _):
        self._ensure_running()
        song = self._live_song()
        if song is not None:
            song.metronome = not song.metronome

    @arm_button.pressed
    def arm_button(self, _):
        self._ensure_running()
        track = self._selected_track()
        if track is None:
            return
        try:
            track.arm = not track.arm
        except Exception:
            log.warning("MC8 Pro: the selected track cannot be record-armed")
        self._update_arm_feedback()

    # ---- track selection ----

    @prev_track_button.pressed
    def prev_track_button(self, _):
        self._move_selection(-1)

    @next_track_button.pressed
    def next_track_button(self, _):
        self._move_selection(1)

    def _selected_track(self):
        song = self._live_song()
        if song is None:
            return None
        track = song.view.selected_track
        return track if liveobj_valid(track) else None

    def _move_selection(self, delta):
        self._ensure_running()
        song = self._live_song()
        if song is None:
            return
        tracks = [t for t in song.visible_tracks if liveobj_valid(t)]
        if not tracks:
            return
        selected = song.view.selected_track
        try:
            index = tracks.index(selected)
        except ValueError:
            # Master, a return track or a track hidden in the mixer
            index = 0 if delta > 0 else len(tracks) - 1
        index = max(0, min(index + delta, len(tracks) - 1))
        song.view.selected_track = tracks[index]
        # Live's own selected-track notification is not delivered to this script,
        # so redraw the ARM switch from here, and once more after Live settles.
        self._sync_selection()
        self._tasks.add(task.sequence(task.wait(0.05), task.run(self._sync_selection)))

    # ---- feedback ----

    def _on_playing_changed(self, *_):
        self._update_play_feedback()

    def _on_metronome_changed(self, *_):
        self._update_metronome_feedback()

    def _on_selected_track_changed(self, *_):
        self._sync_selection()

    def _on_arm_changed(self, *_):
        self._update_arm_feedback()

    def _update_play_feedback(self):
        song = self._live_song()
        self._send_led(self.play_button, song is not None and song.is_playing)

    def _update_metronome_feedback(self):
        song = self._live_song()
        self._send_led(self.metronome_button, song is not None and song.metronome)

    def _update_selection_labels(self):
        track = self._selected_track()
        color = int(track.color_index) if track is not None else GRAY
        self._label(self.prev_track_button, "<", color, "PREV TRACK")
        self._label(self.next_track_button, ">", color, "NEXT TRACK")

    def _update_arm_feedback(self):
        track = self._selected_track()
        armed = bool(track is not None and getattr(track, "arm", False))
        self._send_led(self.arm_button, armed)
        self._paint(self.arm_button, RED if armed else GRAY)

    def _observe_track(self):
        """Re-attach the arm observer whenever the selection moves."""
        if self._arm_slot is not None:
            self._arm_slot.disconnect()
            self._arm_slot = None
        track = self._selected_track()
        if track is None:
            return
        try:
            self._arm_slot = self.register_slot(track, self._on_arm_changed, "arm")
        except Exception:
            log.warning("MC8 Pro: cannot observe record-arm; the ARM switch will not stay in sync")

    # ---- element helpers ----

    def _send_led(self, control, on):
        element = getattr(control, "_control_element", None)
        if element is not None:
            element._do_send_value(127 if on else 0)

    def _safe(self, element, method, arg):
        """One SysEx write that must never take the handler down with it."""
        write = getattr(element, method, None)
        if write is None:
            return
        try:
            write(arg)
        except Exception as error:
            key = (method, str(error))
            if key not in self._write_errors:
                self._write_errors.add(key)
                log.warning("MC8 Pro: %s failed (%s), that write is skipped" % key)

    def _paint(self, control, color_index):
        element = getattr(control, "_control_element", None)
        if element is None:
            return
        color = max(0, min(int(color_index), MAX_COLOR_INDEX))
        self._safe(element, "set_background_color", color)
        self._safe(element, "set_led_color", color)

    def _label(self, control, text, color_index, long_text=None):
        element = getattr(control, "_control_element", None)
        if element is None:
            return
        self._safe(element, "set_display_name", text)
        self._safe(element, "set_toggle_name", text)
        if long_text is not None:
            self._safe(element, "set_long_name", long_text)
        self._paint(control, color_index)
