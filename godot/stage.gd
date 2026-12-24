# SPDX-License-Identifier: MIT
extends RefCounted

## Reads the public exchange format in ../docs/contract.md. No editor import,
## generated .res, static singleton or external plug-in is necessary.
const STRIDE := 36
const REQUIRED := [
	"offset",
	"vertices",
	"indices",
	"id",
	"label",
	"fx",
	"tint",
	"metal",
	"rough",
	"two",
	"cast",
	"opacity",
	"cutoff",
	"map",
	"repeat",
	"emission"
]
var root: String
var failure := ""
var lamp_sites: Array[Vector3] = []
var terrace_sites: Array[Vector3] = []
var guide_sites: Array[Vector3] = []
var _keys: Dictionary = {}
var _textures: Dictionary = {}
var _variants: Dictionary = {}
var _surface_source: String
var _night: float
var _sky_gain: float
var _fitted := false
var _panorama: ImageTexture


func _init(folder: String) -> void:
	root = folder


static func vec3(a: Array) -> Vector3:
	return Vector3(float(a[0]), float(a[1]), float(a[2]))


# Stage XYZ already matches Godot. Change only CCW triangle winding and
# reject bad indices before passing the buffer to the rendering device.
static func godot_indices(indices: PackedInt32Array, count: int) -> PackedInt32Array:
	if indices.size() % 3 != 0:
		return PackedInt32Array()
	for i in range(0, indices.size(), 3):
		var a := indices[i]
		var b := indices[i + 1]
		var c := indices[i + 2]
		if a < 0 or b < 0 or c < 0 or a >= count or b >= count or c >= count:
			return PackedInt32Array()
		indices[i + 1] = c
		indices[i + 2] = b
	return indices


func _resolve(resource_path: String) -> String:
	var cleaned := resource_path.replace("\\", "/").simplify_path()
	if cleaned.is_absolute_path() or cleaned == ".." or cleaned.begins_with("../"):
		failure = "Resource outside stage: " + resource_path
		return ""
	return root.path_join(cleaned)


func document(path: String) -> Dictionary:
	var file_name := _resolve(path)
	if not FileAccess.file_exists(file_name):
		failure = "Cannot read " + file_name
		return {}
	var reader := JSON.new()
	if reader.parse(FileAccess.get_file_as_string(file_name)) != OK:
		failure = "%s line %d: %s" % [path, reader.get_error_line(), reader.get_error_message()]
		return {}
	if not (reader.data is Dictionary) or int(reader.data.get("version", -1)) != 1:
		failure = "Expected stage v1: " + path
		return {}
	return reader.data


func texture(path: String, hdr := false, cutoff := 0.0) -> ImageTexture:
	var key := "%s:%s:%s" % [path, hdr, cutoff]
	if _textures.has(key):
		return _textures[key]
	var file_name := _resolve(path)
	if not FileAccess.file_exists(file_name):
		failure = "Missing texture: " + file_name
		return null
	var img := Image.load_from_file(file_name)
	if img == null or img.is_empty():
		failure = "Cannot decode " + file_name
		return null
	if hdr:
		# Godot decodes Radiance to RGBE9995. Filter in linear half floats.
		img.convert(Image.FORMAT_RGBAH)
	elif img.get_format() != Image.FORMAT_RGBA8:
		img.convert(Image.FORMAT_RGBA8)
	var status: int
	if cutoff > 0.0 and Engine.get_version_info().minor >= 8:
		status = img.call("generate_mipmaps", false, true, cutoff)
	else:
		status = img.generate_mipmaps()
	if status != OK:
		failure = "Mipmap generation failed: " + path
		return null
	var tex := ImageTexture.create_from_image(img)
	if tex == null:
		failure = "Texture upload failed: " + path
		return null
	_textures[key] = tex
	return tex


# Only alpha-blended objects write ALPHA. An unconditional write, including a
# value of 1.0, routes all opaque meshes to the sorted transparent pass.
func _shader(two: bool, repeat: bool, blended: bool) -> Shader:
	var key := int(two) + 2 * int(repeat) + 4 * int(blended)
	if not _variants.has(key):
		var code := _surface_source
		if two:
			code = code.replace("cull_back", "cull_disabled")
		if repeat:
			code = code.replace("repeat_disable", "repeat_enable")
		if blended:
			code = code.replace("/* GLASS_ALPHA */", "ALPHA = alpha_value;")
		var shader := Shader.new()
		shader.code = code
		if shader.get_shader_uniform_list().is_empty():
			failure = "Invalid surface shader variant " + str(key)
			return null
		_variants[key] = shader
	return _variants[key]


func _material(info: Dictionary) -> ShaderMaterial:
	var surface := ShaderMaterial.new()
	var opacity := float(info.opacity)
	var cut := float(info.cutoff)
	surface.shader = _shader(bool(info.two), bool(info.repeat), opacity < 0.99999)
	if surface.shader == null:
		return null
	var tint := Color.from_string("#" + str(info.tint), Color.WHITE).srgb_to_linear()
	surface.set_shader_parameter("albedo_tint", Vector3(tint.r, tint.g, tint.b))
	surface.set_shader_parameter("effect", int(info.fx))
	# The survey merges individual luminaires and parapets into static
	# batches. These are mesh IDs from stage v1, independent of draw order.
	surface.set_shader_parameter("survey_id", int(info.id))
	surface.set_shader_parameter("fitted", _fitted)
	surface.set_shader_parameter("rough", float(info.rough))
	surface.set_shader_parameter("metal", float(info.metal))
	surface.set_shader_parameter("opacity", opacity)
	surface.set_shader_parameter("cutoff", cut)
	surface.set_shader_parameter("warmth", _night)
	surface.set_shader_parameter("glow_color", vec3(info.emission))
	surface.set_shader_parameter("sky_gain", _sky_gain)
	surface.set_shader_parameter("panorama", _panorama)
	if str(info.map) != "":
		var diffuse := texture(str(info.map), false, cut)
		if diffuse == null:
			return null
		surface.set_shader_parameter("mapped", true)
		surface.set_shader_parameter("base_map", diffuse)
	return surface


func _collect_lamps(positions: PackedVector3Array, survey_id: int) -> void:
	# The extra fittings have thousands of small diffusers. Illuminate
	# only the portico ceiling and the shop valances as local light banks.
	if survey_id >= 4200 and survey_id not in [4231, 4242]:
		return
	# One rectangular lens per four unique vertices, in the documented XYZ space.
	if survey_id == 29 and positions.size() % 4 == 0:
		for i in range(0, positions.size(), 4):
			var center := positions[i] + positions[i + 1] + positions[i + 2] + positions[i + 3]
			terrace_sites.append(center * 0.25)
		return
	var low := survey_id == 223
	for p in positions:
		if low and (p.y < 0.065 or p.y > 1.0):
			continue
		if not low and (p.y < 2.8 or p.y > 12.0):
			continue
		var pitch := 7.0 if low else (5.4 if survey_id >= 4200 else 9.0)
		var cell := Vector3i(floori(p.x / pitch), int(low), floori(p.z / pitch))
		if not _keys.has(cell):
			_keys[cell] = true
			if low:
				guide_sites.append(p)
			else:
				lamp_sites.append(p)


func _mesh(stream: FileAccess, info: Dictionary) -> ArrayMesh:
	var count := int(info.vertices)
	var length := int(info.indices)
	var first := int(info.offset)
	if count < 3 or first < 0 or length < 3 or length % 3 != 0:
		failure = "Invalid counts: " + str(info.label)
		return null
	if first + count * STRIDE + length * 4 > stream.get_length():
		failure = "Mesh exceeds scene.bin: " + str(info.label)
		return null
	stream.seek(first)
	var bytes := stream.get_buffer(count * STRIDE)
	var xyz := bytes.to_float32_array()
	var positions := PackedVector3Array()
	var normals := PackedVector3Array()
	var uv := PackedVector2Array()
	var colors := PackedColorArray()
	positions.resize(count)
	normals.resize(count)
	uv.resize(count)
	colors.resize(count)
	# Retain the original sqrt-encoded bytes through ArrayMesh's UNORM8
	# upload. Decode in the shader, before interpolating the linear colours.
	for i in count:
		var j := i * 9
		var c := i * STRIDE + 32
		positions[i] = Vector3(xyz[j], xyz[j + 1], xyz[j + 2])
		normals[i] = Vector3(xyz[j + 3], xyz[j + 4], xyz[j + 5])
		uv[i] = Vector2(xyz[j + 6], xyz[j + 7])
		colors[i] = Color8(bytes[c], bytes[c + 1], bytes[c + 2], 255)
	if _night > 0.01 and (int(info.fx) == 11 or int(info.id) == 29):
		_collect_lamps(positions, int(info.id))
	var indices := godot_indices(stream.get_buffer(length * 4).to_int32_array(), count)
	if indices.size() != length:
		failure = "Invalid index buffer: " + str(info.label)
		return null
	var arrays := []
	arrays.resize(Mesh.ARRAY_MAX)
	arrays[Mesh.ARRAY_VERTEX] = positions
	arrays[Mesh.ARRAY_NORMAL] = normals
	arrays[Mesh.ARRAY_TEX_UV] = uv
	arrays[Mesh.ARRAY_COLOR] = colors
	arrays[Mesh.ARRAY_INDEX] = indices
	var result := ArrayMesh.new()
	result.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arrays)
	if result.get_surface_count() != 1:
		failure = "Mesh upload failed: " + str(info.label)
		return null
	return result


func populate(scene: Node3D, shot: Dictionary, sky_image: ImageTexture) -> bool:
	var manifest := document("scene.json")
	if not manifest.has("data") or not manifest.has("meshes") or manifest.meshes.is_empty():
		if failure.is_empty():
			failure = "Empty scene.json"
		return false
	var data_file := _resolve(str(manifest.data))
	var stream := FileAccess.open(data_file, FileAccess.READ)
	if stream == null:
		failure = "Missing scene data: " + data_file
		return false
	_surface_source = FileAccess.get_file_as_string("res://surface.gdshader")
	_night = float(shot.night)
	_sky_gain = float(shot.skyGain)
	_panorama = sky_image
	for entry: Dictionary in manifest.meshes:
		if int(entry.get("id", -1)) == 4201:
			_fitted = true
			break
	var faces := 0
	for info: Dictionary in manifest.meshes:
		if not info.has_all(REQUIRED):
			failure = "Incomplete mesh record in scene.json"
			return false
		var mesh := _mesh(stream, info)
		if mesh == null:
			return false
		var surface := _material(info)
		if surface == null:
			return false
		mesh.surface_set_material(0, surface)
		var item := MeshInstance3D.new()
		item.name = "Survey_%d" % int(info.id)
		item.mesh = mesh
		# Only plaza glazing, the stone and metal receive the foyer probe.
		# Keep layer 1 visible to the two production cameras.
		if int(info.fx) in [6, 15, 22, 33, 14] or int(info.id) in [30, 34, 58, 70]:
			item.layers |= 4
		if not info.cast:
			item.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		elif info.two:
			item.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_DOUBLE_SIDED
		scene.add_child(item)
		faces += int(info.indices)
	stream.close()
	print(
		(
			"Godot stage: %d meshes, %d triangles, %d textures."
			% [manifest.meshes.size(), int(faces / 3.0), _textures.size()]
		)
	)
	return true
