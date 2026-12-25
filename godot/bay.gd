# SPDX-License-Identifier: MIT
extends RefCounted

## One main camera, a reflection camera with its own exposure, and a single
## continuous, camera-centred mesh. Only the main camera sees layer two.
const Stage = preload("res://stage.gd")
const Lighting = preload("res://lighting.gd")
const Job = preload("res://job.gd")
const TIDE := -2.35
const SIZE := Vector2i(1280, 720)

var camera: Camera3D
var render_target: SubViewport
var _surface: MeshInstance3D
var _water: ShaderMaterial
var _mirror: Camera3D


static func reflection_pose(source: Transform3D) -> Transform3D:
	var flip := Vector3(1, -1, 1)
	var eye := source.origin * flip + 2.0 * TIDE * Vector3.UP
	var basis := source.basis
	# Keep right unchanged on the horizontal axis. Reflecting and inverting
	# up restores a proper rotation while mirroring the vertical camera ray.
	var axes := Basis(basis.x * flip, -basis.y * flip, basis.z * flip)
	return Transform3D(axes, eye)


func _target(parent: Node, pixels: Vector2i, msaa: int) -> SubViewport:
	var result := SubViewport.new()
	result.size = pixels
	result.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	result.render_target_clear_mode = SubViewport.CLEAR_MODE_ALWAYS
	result.use_taa = false
	result.use_debanding = false
	if msaa == 2:
		result.msaa_3d = Viewport.MSAA_2X
	elif msaa == 4:
		result.msaa_3d = Viewport.MSAA_4X
	elif msaa == 8:
		result.msaa_3d = Viewport.MSAA_8X
	parent.add_child(result)
	return result


func _lens(parent: SubViewport, layers: int) -> Camera3D:
	var result := Camera3D.new()
	result.keep_aspect = Camera3D.KEEP_HEIGHT
	result.near = 0.25
	result.far = 30000.0
	result.cull_mask = layers
	parent.add_child(result)
	result.current = true
	return result


func build(parent: Node, job: Job) -> String:
	var stage := job.stage
	var shot := job.shot
	var sky := stage.texture(str(shot.sky), true)
	if sky == null:
		return stage.failure
	render_target = _target(parent, SIZE * job.sampling, job.aa)
	render_target.world_3d = World3D.new()
	camera = _lens(render_target, 3)
	var scene := Node3D.new()
	render_target.add_child(scene)
	if not stage.populate(scene, shot, sky):
		return stage.failure
	var mirror_vp: SubViewport
	if job.mirror:
		# A child viewport draws before its parent. They see the exact same
		# geometry and lights; no scene is cloned for planar reflection.
		var mirror_size := Vector2i(1920, 1080) if job.sampling > 1 else SIZE
		mirror_vp = _target(render_target, mirror_size, mini(2, job.aa))
		mirror_vp.use_hdr_2d = true
		mirror_vp.world_3d = render_target.world_3d
		_mirror = _lens(mirror_vp, 1)
	if not Lighting.place(scene, _mirror, shot, stage, sky, job.probe):
		return "Sky shader failed"
	if not _ocean(scene, shot, sky, mirror_vp):
		return "Water shader failed"
	return ""


func _ocean(scene: Node3D, shot: Dictionary, sky: ImageTexture, mirror_vp: SubViewport) -> bool:
	_surface = MeshInstance3D.new()
	_surface.name = "Inlet water"
	_surface.layers = 2
	_surface.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	var patch := PlaneMesh.new()
	patch.size = Vector2(2.0, 2.0)
	patch.subdivide_width = 383
	patch.subdivide_depth = 383
	_surface.mesh = patch
	_surface.custom_aabb = AABB(Vector3(-30008, -0.22, -30008), Vector3(60016, 0.44, 60016))
	var shader := Shader.new()
	shader.code = FileAccess.get_file_as_string("res://sea.gdshader")
	if shader.get_shader_uniform_list().is_empty():
		return false
	_water = ShaderMaterial.new()
	_water.shader = shader
	_water.set_shader_parameter("panorama", sky)
	_water.set_shader_parameter("sky_gain", float(shot.skyGain))
	_water.set_shader_parameter("mean_level", TIDE)
	_water.set_shader_parameter("sun_direction", Stage.vec3(shot.sun).normalized())
	_water.set_shader_parameter("sun_lambert", Stage.vec3(shot.sunColor))
	_water.set_shader_parameter("air_color", Lighting.airlight(shot))
	_water.set_shader_parameter("extinction", Lighting.extinction(shot))
	_water.set_shader_parameter("night", float(shot.night))
	_water.set_shader_parameter("mirror_enabled", mirror_vp != null)
	if mirror_vp != null:
		_water.set_shader_parameter("mirror_image", mirror_vp.get_texture())
		_water.set_shader_parameter("mirror_recover", 1.0 / Lighting.REFLECTION_GAIN)
	_surface.material_override = _water
	scene.add_child(_surface)
	return true


func pose(frame: Dictionary) -> void:
	var eye := Stage.vec3(frame.eye)
	var target := Stage.vec3(frame.target)
	var axis := Vector3.UP
	if absf((target - eye).normalized().dot(axis)) > 0.999999:
		axis = Vector3.FORWARD
	camera.look_at_from_position(eye, target, axis)
	camera.fov = float(frame.vfov)
	sync(float(frame.time))


func sync(seconds: float) -> void:
	var p := camera.global_position
	_water.set_shader_parameter("seconds", seconds)
	_surface.position = Vector3(p.x, TIDE, p.z)
	_water.set_shader_parameter("mesh_scale", clampf(69.0 + absf(p.y - TIDE) * 0.84, 69.0, 310.0))
	if _mirror == null:
		return
	_mirror.global_transform = reflection_pose(camera.global_transform)
	var reflected_basis := _mirror.global_basis
	var f := tan(deg_to_rad(camera.fov * 0.5)) * 1.16
	_mirror.fov = rad_to_deg(2.0 * atan(f))
	_water.set_shader_parameter("mirror_right", reflected_basis.x)
	_water.set_shader_parameter("mirror_up", reflected_basis.y)
	_water.set_shader_parameter("mirror_forward", -reflected_basis.z)
	_water.set_shader_parameter("mirror_focal", Vector2(0.5 * 9.0 / 16.0, 0.5) / f)
