# SPDX-License-Identifier: MIT
extends SceneTree

## CPU-only checks. Run with --headless --script res://verify.gd from
## this project. The optional --stage path exercises the public shot list.
const Stage = preload("res://stage.gd")
const Bay = preload("res://bay.gd")
const Job = preload("res://job.gd")

var _errors := 0
var _checks := 0


func _check(ok: bool, label: String) -> void:
	_checks += 1
	if not ok:
		_errors += 1
		printerr("GODOT_VERIFY_FAIL ", label)


func _winding() -> void:
	var src := PackedInt32Array([0, 1, 2, 2, 1, 3])
	var cw := Stage.godot_indices(src, 4)
	_check(cw == PackedInt32Array([0, 2, 1, 2, 3, 1]), "right-handed CCW to Godot CW")
	for broken in [[0, 1], [0, -1, 2], [0, 1, 4]]:
		var dst := Stage.godot_indices(PackedInt32Array(broken), 4)
		_check(dst.is_empty(), "bad triangle rejected")


func _reflection() -> void:
	for eye in [Vector3(149, 62, 184), Vector3(297, 4.9, 80), Vector3(0, -1.8, -111)]:
		var point := Vector3(-9.4, Bay.TIDE, 5.2)
		var camera := Transform3D(Basis.IDENTITY, eye).looking_at(point)
		var mirror := Bay.reflection_pose(camera)
		var ray := (point - mirror.origin).normalized()
		_check(is_equal_approx(mirror.basis.determinant(), 1.0), "proper rotation")
		_check(ray.is_equal_approx(-mirror.basis.z), "mean water ray")
		_check(Bay.reflection_pose(mirror).is_equal_approx(camera), "double reflection")


func _args() -> void:
	var job := Job.new()
	var frame := {"eye": [23, 11, -9], "target": [-1, 10, 1], "vfov": 43, "time": 6.25}
	job.shot = {"id": "short", "frames": [frame, frame, frame]}
	_check(job._validate_frames({"first": 1, "end": 3}) == "", "partial job")
	_check(job.first == 1 and job.end == 3, "preserve frame numbers")
	for invalid in [{"first": -1}, {"first": 2, "end": 2}, {"end": 4}]:
		_check(job._validate_frames(invalid) != "", "range checked")
	_check(job._output({"warmup": 2}) == "" and job.warmup >= 12, "probe warm-up")
	var lite := {"warmup": 2, "probe": 0, "mirror": 0}
	_check(job._output(lite) == "" and job.warmup == 2 and not job.mirror, "quick check")
	_check(job._output({"msaa": 3}) != "", "reject invalid MSAA")
	_check(job._output({"probe": -1}) != "", "reject invalid probe mode")


func _initialize() -> void:
	_winding()
	_reflection()
	_args()
	var args := OS.get_cmdline_user_args()
	if not args.is_empty():
		var job := Job.new()
		var note := job.parse(args)
		_check(note.is_empty(), "stage: " + note)
		if note.is_empty():
			print("GODOT_VERIFY_SHOT ", job.shot.id, " ", job.first, " ", job.end)
	print("GODOT_VERIFY_END ", _checks, " checks, ", _errors, " failed")
	quit(0 if _errors == 0 else 1)
