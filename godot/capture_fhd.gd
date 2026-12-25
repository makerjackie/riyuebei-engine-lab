# SPDX-License-Identifier: MIT
# Run with --script res://capture_fhd.gd before the normal batch arguments.
# The 720p player and its source files stay identical to the measured archive.
extends SceneTree


class FullBay:
	extends "res://bay.gd"

	# Scale both offscreen targets before creation. This preserves the ratio
	# between the main pass and the mirror, including the --scale 1 path.
	func _target(parent: Node, pixels: Vector2i, msaa: int) -> SubViewport:
		return super._target(parent, pixels * 3 / 2, msaa)


class FullCapture:
	extends "res://main.gd"

	const OUTPUT := Vector2i(1920, 1080)

	func _ready() -> void:
		_bay = FullBay.new()
		super._ready()

	func _capture() -> void:
		# The regular player resolves all captures to Bay.SIZE. Keep its
		# warmup, pose timing, readback and sRGB conversion for this target.
		print("GODOT_CAPTURE_SIZE ", OUTPUT, " render=", _bay.render_target.size)
		for i in _job.warmup:
			await RenderingServer.frame_post_draw
			await get_tree().process_frame
		for i in range(_job.first, _job.end):
			_bay.pose(_job.frames[i])
			await RenderingServer.frame_post_draw
			var image := _bay.render_target.get_texture().get_image()
			if image == null or image.is_empty() or image.get_size() != OUTPUT * _job.sampling:
				_fail("Failed FHD readback for frame %d" % i)
				return
			if _job.sampling > 1:
				image.resize(OUTPUT.x, OUTPUT.y, Image.INTERPOLATE_LANCZOS)
			image.convert(Image.FORMAT_RGB8)
			var filename := _job.output.path_join("%05d.png" % i)
			if image.get_size() != OUTPUT or image.save_png(filename) != OK:
				_fail("Could not save " + filename)
				return
			if i == _job.first or (i + 1) % 10 == 0 or i + 1 == _job.end:
				print("GODOT_FRAME ", i, " t=", _job.frames[i].time, " ", filename)
			if i + 1 < _job.end:
				await get_tree().process_frame
		print("GODOT_JOB_END: ", _job.shot.id, " ", _job.end - _job.first, " frames")
		get_tree().quit(0)


func _initialize() -> void:
	root.add_child.call_deferred(FullCapture.new())
