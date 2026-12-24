# SPDX-License-Identifier: MIT
extends RefCounted

## Jobs are standalone dictionaries so a range can be re-rendered exactly.
const Stage = preload("res://stage.gd")
const NUMBER_FIELDS := ["first", "end", "msaa", "scale", "warmup", "mirror", "probe"]
const TEXT_FIELDS := ["stage", "shot", "out"]
const SHOT_FIELDS := ["id", "sky", "skyGain", "sun", "sunColor", "night", "fog", "haze", "frames"]
const FRAME_FIELDS := ["eye", "target", "vfov", "time"]
var output := ""
var shot: Dictionary = {}
var first := 0
var end := -1
var frames: Array = []
var warmup := 12
var sampling := 1
var mirror := true
var probe := true
var aa := 2
var stage: Stage
var is_batch := false


static func absolute(value: String) -> String:
	var unified := value.replace("\\", "/")
	if unified.is_absolute_path():
		return ProjectSettings.globalize_path(unified).simplify_path()
	return ProjectSettings.globalize_path("res://").path_join(unified).simplify_path()


func parse(args: PackedStringArray) -> String:
	var settings := {}
	var position := 0
	if args.size() >= 2 and args[0] == "--job":
		var doc := JSON.new()
		var data := FileAccess.get_file_as_string(absolute(args[1]))
		if doc.parse(data.trim_prefix("\ufeff")) != OK or not doc.data is Dictionary:
			return "Cannot parse job file: " + args[1]
		settings = doc.data
		position = 2
	while position < args.size():
		var key := args[position].trim_prefix("--")
		if not args[position].begins_with("--") or position + 1 >= args.size():
			return "Expected --key value, got: " + args[position]
		settings[key] = args[position + 1]
		position += 2
	for key: String in settings:
		if key in NUMBER_FIELDS:
			var value := str(settings[key])
			if not value.is_valid_float() or value.to_float() != floorf(value.to_float()):
				return "Expected integer for " + key
			settings[key] = int(settings[key])
		elif key not in TEXT_FIELDS:
			return "Unknown job argument: " + key

	var result := _read_shots(settings)
	if not result.is_empty():
		return result
	return _output(settings)


func _read_shots(settings: Dictionary) -> String:
	var folder := str(settings.get("stage", "../stage"))
	stage = Stage.new(absolute(folder))
	var catalog := stage.document("shots.json")
	if not stage.failure.is_empty():
		return stage.failure
	if int(catalog.get("width", 0)) != 1280 or int(catalog.get("height", 0)) != 720:
		return "Expected 1280x720 in shots.json"
	if int(catalog.get("fps", 0)) != 30 or not catalog.has("shots"):
		return "Expected a 30 fps shot list"
	var id := str(settings.get("shot", ""))
	for item: Dictionary in catalog.shots:
		if id.is_empty() or str(item.id) == id:
			shot = item
			break
	if shot.is_empty() or not shot.has_all(SHOT_FIELDS):
		return "Unknown or incomplete shot: " + id
	return _validate_frames(settings)


func _validate_frames(settings: Dictionary) -> String:
	frames = shot.frames
	first = int(settings.get("first", 0))
	end = int(settings.get("end", frames.size()))
	if first < 0 or end <= first or end > frames.size():
		return "Invalid range [%d,%d) for %s (%d frames)" % [first, end, shot.id, frames.size()]
	for i in range(first, end):
		var f: Dictionary = frames[i]
		if not f.has_all(FRAME_FIELDS) or float(f.vfov) <= 0.0 or float(f.vfov) >= 179.0:
			return "Invalid camera frame %d" % i
		if Stage.vec3(f.eye).is_equal_approx(Stage.vec3(f.target)):
			return "Eye and target coincide in frame %d" % i

	return ""


func _output(settings: Dictionary) -> String:
	is_batch = settings.has("out")
	sampling = int(settings.get("scale", 2 if is_batch else 1))
	aa = int(settings.get("msaa", 2 if is_batch else 4))
	warmup = int(settings.get("warmup", warmup))
	var use_mirror := int(settings.get("mirror", 1))
	var use_probe := int(settings.get("probe", 1))
	if use_mirror not in [0, 1] or use_probe not in [0, 1]:
		return "Expected --mirror 0|1, --probe 0|1"
	mirror = use_mirror == 1
	probe = use_probe == 1
	if sampling not in [1, 2] or aa not in [0, 2, 4, 8] or warmup < 1 or warmup > 240:
		return "Expected --scale 1|2, --msaa 0|2|4|8 and --warmup 1..240"
	if probe:
		# First render the six cube faces, then the eight roughness levels.
		# Include a guard so even a one-frame job starts with filtered glass.
		warmup = maxi(12, warmup)
	if is_batch:
		if str(settings.out).strip_edges().is_empty():
			return "Specify the output directory"
		output = absolute(str(settings.out))
		if output == stage.root or output.begins_with(stage.root.trim_suffix("/") + "/"):
			return "Output must be outside the shared stage"
		var status := DirAccess.make_dir_recursive_absolute(output)
		if status != OK:
			return "Cannot create output directory: " + output
	return ""
