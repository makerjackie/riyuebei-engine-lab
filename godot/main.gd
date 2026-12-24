# SPDX-License-Identifier: MIT
extends Node

const Job = preload("res://job.gd")
const Bay = preload("res://bay.gd")

var _job := Job.new()
var _bay := Bay.new()
var _preview := false
var _play := false
var _free := false
var _frame := 0
var _step := 0
var _look := Vector2.ZERO


func _ready() -> void:
	set_process(false)
	call_deferred("_start")


func _fail(note: String) -> void:
	printerr("GODOT_JOB_ERROR: ", note)
	get_tree().quit(1)


func _start() -> void:
	var note := _job.parse(OS.get_cmdline_user_args())
	if not note.is_empty():
		_fail(note)
		return
	var driver := RenderingServer.get_current_rendering_driver_name()
	var method := RenderingServer.get_current_rendering_method()
	if method != "forward_plus" or RenderingServer.get_rendering_device() == null:
		_fail("A real Forward+ device is required. Remove --headless.")
		return
	if _job.is_batch and driver != "vulkan":
		_fail("Use --rendering-driver vulkan for the common batch.")
		return
	print(
		"GODOT_JOB_START: ",
		Engine.get_version_info().string,
		" ",
		method,
		" ",
		driver,
		" ",
		RenderingServer.get_video_adapter_name(),
		" ",
		_job.shot.id,
		" [",
		_job.first,
		", ",
		_job.end,
		")"
	)
	note = _bay.build(self, _job)
	if not note.is_empty():
		_fail(note)
		return
	_frame = _job.first
	_bay.pose(_job.frames[_frame])
	# The window is only a monitor. No desktop sizing, system DPI, overlay
	# or input can affect the fixed-size render target used for capture.
	var monitor := TextureRect.new()
	monitor.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	monitor.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
	monitor.mouse_filter = Control.MOUSE_FILTER_IGNORE
	monitor.texture = _bay.render_target.get_texture()
	add_child(monitor)
	monitor.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	if _job.is_batch:
		await _capture()
	else:
		_preview = true
		Engine.max_fps = 30
		set_process(true)
		print("Preview: Space play, [ ] step, RMB turn, WASD/QE move, Shift fast, Home reset.")


func _capture() -> void:
	for i in _job.warmup:
		await RenderingServer.frame_post_draw
		await get_tree().process_frame
	for i in range(_job.first, _job.end):
		_bay.pose(_job.frames[i])
		await RenderingServer.frame_post_draw
		var image := _bay.render_target.get_texture().get_image()
		if image == null or image.is_empty() or image.get_size() != Bay.SIZE * _job.sampling:
			_fail("Failed readback for frame %d" % i)
			return
		# Forward+ with use_hdr_2d=false already returned sRGB, top row
		# first. Keep the 8-bit display encoding. No extra gamma conversion.
		if _job.sampling > 1:
			image.resize(Bay.SIZE.x, Bay.SIZE.y, Image.INTERPOLATE_LANCZOS)
		image.convert(Image.FORMAT_RGB8)
		var filename := _job.output.path_join("%05d.png" % i)
		if image.save_png(filename) != OK:
			_fail("Could not save " + filename)
			return
		if i == _job.first or (i + 1) % 10 == 0 or i + 1 == _job.end:
			print("GODOT_FRAME ", i, " t=", _job.frames[i].time, " ", filename)
		if i + 1 < _job.end:
			await get_tree().process_frame
	print("GODOT_JOB_END: ", _job.shot.id, " ", _job.end - _job.first, " frames")
	get_tree().quit(0)


func _reset(frame: int) -> void:
	_free = false
	_step = 0
	_frame = wrapi(frame, _job.first, _job.end)
	_bay.pose(_job.frames[_frame])


func _detach() -> void:
	if not _free:
		_look = Vector2(_bay.camera.rotation.y, _bay.camera.rotation.x)
		_free = true


func _input(event: InputEvent) -> void:
	if not _preview:
		return
	if event is InputEventKey and event.pressed and not event.echo:
		match event.keycode:
			KEY_ESCAPE:
				get_tree().quit()
			KEY_HOME:
				_play = false
				_reset(_job.first)
			KEY_SPACE:
				_play = not _play
			KEY_BRACKETLEFT, KEY_BRACKETRIGHT:
				_play = false
				_reset(_frame + (1 if event.keycode == KEY_BRACKETRIGHT else -1))
	if event is InputEventMouseMotion and event.button_mask & MOUSE_BUTTON_MASK_RIGHT:
		_detach()
		_look -= event.relative * 0.00275
		_look.y = clampf(_look.y, -1.566, 1.566)
		_bay.camera.rotation = Vector3(_look.y, _look.x, 0.0)
	if event is InputEventMouseButton and event.pressed:
		if event.button_index in [MOUSE_BUTTON_WHEEL_UP, MOUSE_BUTTON_WHEEL_DOWN]:
			_detach()
			var change := -3.0 if event.button_index == MOUSE_BUTTON_WHEEL_UP else 3.0
			_bay.camera.fov = clampf(_bay.camera.fov + change, 15.0, 102.0)


func _axis(positive: Key, negative: Key) -> float:
	var sign_a := float(Input.is_physical_key_pressed(positive))
	return sign_a - float(Input.is_physical_key_pressed(negative))


func _process(delta: float) -> void:
	var input := Vector3(_axis(KEY_D, KEY_A), _axis(KEY_E, KEY_Q), _axis(KEY_S, KEY_W))
	if not input.is_zero_approx():
		_detach()
		var speed := 84.0 if Input.is_key_pressed(KEY_SHIFT) else 15.0
		_bay.camera.position += _bay.camera.basis * input.normalized() * speed * minf(delta, 0.1)
		_bay.camera.position.y = maxf(-1.97, _bay.camera.position.y)
	if _free:
		if _play:
			_step += 1
		_bay.sync(float(_job.frames[_frame].time) + _step / 30.0)
	elif _play:
		_reset(_frame + 1)
