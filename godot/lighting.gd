# SPDX-License-Identifier: MIT
extends RefCounted

const Stage = preload("res://stage.gd")
const REFLECTION_GAIN := 0.125


static func _high_sun(shot: Dictionary) -> float:
	return smoothstep(0.36, 0.74, float(shot.sun[1]))


static func extinction(shot: Dictionary) -> float:
	# The water and its reflection camera must use the same visibility.
	return float(shot.fog) * lerpf(0.67, 0.81, float(shot.night))


static func airlight(shot: Dictionary) -> Vector3:
	# Calibrate the diffuse part of the haze to a blue maritime horizon.
	# Direct sunlight is in the HDR itself. Keep the stage extinction in m^-1.
	# At high solar elevations most forward scattering lies above the
	# distant waterfront. Preserve the cool side-scattering component.
	var day := Vector3(0.487, 0.521, 0.586).lerp(Vector3(0.28, 0.364, 0.447), _high_sun(shot))
	var sunset := Vector3(0.23, 0.259, 0.321)
	var twilight := Vector3(0.46, 0.486, 0.59)
	var night := float(shot.night)
	var sky := day.lerp(sunset, smoothstep(0.0, 0.77, night))
	return Stage.vec3(shot.haze) * sky.lerp(twilight, smoothstep(0.78, 1.0, night))


static func _sky(panorama: ImageTexture, shot: Dictionary) -> Sky:
	var shader := Shader.new()
	shader.code = FileAccess.get_file_as_string("res://sky.gdshader")
	if shader.get_shader_uniform_list().is_empty():
		return null
	var material := ShaderMaterial.new()
	material.shader = shader
	material.set_shader_parameter("panorama", panorama)
	material.set_shader_parameter("sky_gain", float(shot.skyGain))
	material.set_shader_parameter("air_color", airlight(shot))
	var sky := Sky.new()
	sky.sky_material = material
	sky.radiance_size = Sky.RADIANCE_SIZE_512
	sky.process_mode = Sky.PROCESS_MODE_QUALITY
	return sky


static func _environment(shot: Dictionary, sky: Sky, mirror: bool) -> Environment:
	var env := Environment.new()
	var noon := _high_sun(shot)
	var night := float(shot.night)
	var blue_hour := smoothstep(0.79, 1.0, night)
	env.background_mode = Environment.BG_SKY
	env.sky = sky
	env.ambient_light_source = Environment.AMBIENT_SOURCE_SKY
	# Forward+ blends ambient colour * energy with the diffuse sky.
	# Reducing just the colour energy has no effect at sky contribution 1.0.
	env.ambient_light_sky_contribution = lerpf(0.727, 0.601, night) - 0.07 * noon
	env.ambient_light_color = Color(0.592, 0.723, 0.982)
	env.ambient_light_energy = lerpf(0.03, 0.052, night) + 0.096 * blue_hour
	env.reflected_light_source = Environment.REFLECTION_SOURCE_SKY
	env.fog_mode = Environment.FOG_MODE_EXPONENTIAL
	env.fog_enabled = float(shot.fog) > 0
	env.fog_density = extinction(shot)
	env.fog_sky_affect = 0.0
	env.fog_sun_scatter = 0.0
	var haze := airlight(shot)
	var peak := maxf(1.0, maxf(haze.x, maxf(haze.y, haze.z)))
	haze /= peak
	env.fog_light_color = Color(haze.x, haze.y, haze.z).linear_to_srgb()
	env.fog_light_energy = peak
	if mirror:
		# Preserve bright detail in an offscreen linear half-float target.
		# Undo this fixed headroom on the water, before its one display curve.
		env.tonemap_mode = Environment.TONE_MAPPER_LINEAR
		env.tonemap_exposure = REFLECTION_GAIN
		return env
	env.tonemap_mode = Environment.TONE_MAPPER_AGX
	env.tonemap_exposure = 0.96
	# Soften just the toe near the end of twilight without turning up
	# exposure or clipping the illuminated screens.
	env.tonemap_agx_contrast = lerpf(1.35, 1.265, blue_hour)
	env.tonemap_agx_white = 12.0
	env.adjustment_enabled = true
	env.adjustment_contrast = lerpf(1.026, 1.012, blue_hour) + 0.056 * noon
	env.adjustment_saturation = 1.19 + 0.068 * noon - 0.058 * blue_hour
	env.ssao_enabled = true
	env.ssao_radius = 1.9 + 0.61 * noon
	env.ssao_power = 1.42 + 0.12 * noon
	env.ssao_intensity = 1.52 + 0.21 * noon
	env.ssao_detail = 0.65
	env.ssao_light_affect = 0.1
	env.ssao_sharpness = 0.85
	env.glow_enabled = true
	env.glow_blend_mode = Environment.GLOW_BLEND_MODE_ADDITIVE
	env.glow_intensity = lerpf(0.037, 0.089, float(shot.night))
	env.glow_bloom = 0.0
	env.glow_hdr_threshold = 1.12
	env.glow_hdr_scale = 1.42
	env.glow_hdr_luminance_cap = 9.0
	return env


static func _sun(scene: Node3D, shot: Dictionary) -> void:
	var direction := Stage.vec3(shot.sun).normalized()
	var radiance := Stage.vec3(shot.sunColor)
	var intensity := maxf(radiance.x, maxf(radiance.y, radiance.z))
	if intensity < 0.0001 or direction.is_zero_approx():
		return
	var light := DirectionalLight3D.new()
	scene.add_child(light)
	light.name = "Direct sun"
	# Godot applies PI internally outside physical light units. Keep the
	# white-on-normal illumination in the shared stage's linear units.
	light.light_energy = intensity
	radiance /= intensity
	light.light_color = Color(radiance.x, radiance.y, radiance.z).linear_to_srgb()
	light.light_angular_distance = 0.43
	light.sky_mode = DirectionalLight3D.SKY_MODE_LIGHT_ONLY
	var up := Vector3.FORWARD if absf(direction.y) > 0.999 else Vector3.UP
	light.look_at(-direction, up)
	light.shadow_enabled = true
	light.directional_shadow_mode = DirectionalLight3D.SHADOW_PARALLEL_4_SPLITS
	light.directional_shadow_blend_splits = true
	# A single stable cascade range per shot avoids split changes on job cuts.
	var distance := 0.0
	for frame: Dictionary in shot.frames:
		distance = maxf(distance, Stage.vec3(frame.eye).distance_to(Stage.vec3(frame.target)))
	light.directional_shadow_max_distance = clampf(distance + 270.0, 370.0, 2200.0)
	light.directional_shadow_split_1 = 0.055
	light.directional_shadow_split_2 = 0.19
	light.directional_shadow_split_3 = 0.50
	light.directional_shadow_fade_start = 0.87
	light.directional_shadow_pancake_size = 110.0
	light.shadow_bias = 0.035
	light.shadow_normal_bias = 0.71


static func _lamps(scene: Node3D, stage: Stage, night: float) -> void:
	if night < 0.01:
		return
	# Spots on the plaza and the sedum follow the survey geometry. Only
	# simulate local bounce from the projectors; screen wash is evaluated
	# directly in the material to keep its luminance stable across all rails.
	var groups := [stage.lamp_sites, stage.terrace_sites, stage.guide_sites]
	var budgets := [64, 76, 48]
	var offsets := [-0.31, 0.45, 0.68]
	var colours := [Color(1, 0.81, 0.62), Color(1, 0.939, 0.87), Color(1, 0.88, 0.719)]
	var watts := [1.34, 0.84, 0.46]
	var reach := [10.3, 7.4, 5.8]
	for group in groups.size():
		var sites: Array[Vector3] = groups[group]
		var step := maxi(1, ceili(float(sites.size()) / budgets[group]))
		for i in range(0, sites.size(), step):
			var lamp := OmniLight3D.new()
			lamp.position = sites[i] + Vector3.UP * offsets[group]
			lamp.light_color = colours[group]
			lamp.light_energy = watts[group] * night
			lamp.omni_range = reach[group]
			lamp.omni_attenuation = 1.23
			lamp.light_specular = 0.42
			scene.add_child(lamp)


static func _foyer_probe(scene: Node3D) -> void:
	# A single static local cubemap captures the true shops opposite
	# the theatre. Exclude the ocean, whose optics are camera dependent.
	var probe := ReflectionProbe.new()
	probe.name = "Plaza reflections"
	probe.position = Vector3(13, 4.8, 73)
	probe.size = Vector3(164, 27, 174)
	probe.origin_offset = Vector3(2, -1.2, 19)
	probe.cull_mask = 1
	probe.reflection_mask = 4
	probe.max_distance = 237.0
	probe.blend_distance = 6.0
	probe.enable_shadows = true
	probe.intensity = 0.87
	probe.update_mode = ReflectionProbe.UPDATE_ONCE
	scene.add_child(probe)


static func place(
	scene: Node3D,
	reflection: Camera3D,
	shot: Dictionary,
	stage: Stage,
	panorama: ImageTexture,
	use_probe: bool
) -> bool:
	var sky := _sky(panorama, shot)
	if sky == null:
		return false
	var lighting := WorldEnvironment.new()
	lighting.environment = _environment(shot, sky, false)
	scene.add_child(lighting)
	if reflection != null:
		reflection.environment = _environment(shot, sky, true)
	_sun(scene, shot)
	_lamps(scene, stage, float(shot.night))
	if use_probe:
		_foyer_probe(scene)
	return true
