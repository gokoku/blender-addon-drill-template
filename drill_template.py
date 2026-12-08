"""Export a selected mesh as a full-size A4 drilling template SVG."""

bl_info = {
    "name": "Drill Template",
    "author": "Codex",
    "version": (0, 1, 4),
    "blender": (4, 2, 0),
    "location": "View3D > Sidebar > Drill Template",
    "description": "Export an orthographic, full-size SVG template",
    "category": "Import-Export",
}

import math
import os
import tempfile
import xml.etree.ElementTree as ET

try:
    import bpy
except ModuleNotFoundError:
    bpy = None


A4_MM = {"PORTRAIT": (210.0, 297.0), "LANDSCAPE": (297.0, 210.0)}
PAGE_MARGIN_MM = 10.0
CALIBRATION_BAND_MM = 20.0
RENDER_DPI = 600
LINE_WIDTH_MM = 0.25


def millimeters_per_blender_unit(scale_length):
    if not math.isfinite(scale_length) or scale_length <= 0:
        raise ValueError("Unit Scale は0より大きい有限値にしてください")
    return scale_length * 1000.0


def page_dimensions(orientation):
    return A4_MM[orientation]


def render_resolution(orientation):
    unit = round(RENDER_DPI * 3.0 / 25.4)
    return (70 * unit, 99 * unit) if orientation == "PORTRAIT" else (99 * unit, 70 * unit)


def orthographic_page_settings(resolution_x, resolution_y, page_width_mm, page_height_mm, mm_per_bu):
    """Map the full A4 page to the orthographic camera (ortho_scale follows sensor fit axis)."""
    page_w_bu = page_width_mm / mm_per_bu
    page_h_bu = page_height_mm / mm_per_bu
    if resolution_x >= resolution_y:
        return "HORIZONTAL", page_w_bu
    return "VERTICAL", page_h_bu


def freestyle_render_engine(engine_identifiers, blender_version):
    """Pick an EEVEE engine id for this Blender version (4.2 EEVEE Next vs 5.x EEVEE)."""
    if blender_version >= (5, 0, 0):
        candidates = ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT")
    elif blender_version >= (4, 2, 0):
        candidates = ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE")
    else:
        candidates = ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT")
    for engine in candidates:
        if engine in engine_identifiers:
            return engine
    raise ValueError("Freestyleに対応したレンダーエンジンが見つかりません")


def primary_view_layer_index(view_layer_count, active_index):
    """Pick a safe view layer index when the collection may be empty (Blender 5.x temp scenes)."""
    if active_index is not None and 0 <= active_index < view_layer_count:
        return active_index
    if view_layer_count > 0:
        return 0
    return None


def resolve_view_layer(view_layers, new_name="Drill Template"):
    """Return a view layer; ViewLayers.active was removed in Blender 5.x."""
    if len(view_layers) == 0:
        return None
    return view_layers[0]


def ensure_freestyle_lineset(lineset_count):
    """Freestyle linesets are empty on new scenes until one is added."""
    return 0 if lineset_count > 0 else None


def apply_freestyle_render_engine(scene):
    """Set scene render engine; global RNA enums can list ids that assignment rejects (e.g. 5.x)."""
    version = bpy.app.version
    if version >= (5, 0, 0):
        ordered = ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT")
    elif version >= (4, 2, 0):
        ordered = ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE")
    else:
        ordered = ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT")
    for engine in ordered:
        try:
            scene.render.engine = engine
        except (TypeError, ValueError):
            continue
        if scene.render.engine == engine:
            return engine
    raise ValueError("Freestyleに対応したレンダーエンジンが見つかりません")


def fits_a4(width_mm, height_mm, orientation, calibration_line):
    page_width, page_height = page_dimensions(orientation)
    usable_width = page_width - 2 * PAGE_MARGIN_MM
    usable_height = page_height - 2 * PAGE_MARGIN_MM
    if calibration_line:
        usable_height -= CALIBRATION_BAND_MM
    return width_mm <= usable_width and height_mm <= usable_height


def normalize_svg(svg_text, page_width_mm, page_height_mm, calibration_line):
    root = ET.fromstring(svg_text)
    pixel_width = float(root.attrib["width"])
    pixel_height = float(root.attrib["height"])
    if pixel_width <= 0 or pixel_height <= 0:
        raise ValueError("Freestyle SVGの画像サイズが不正です")
    if not root.findall(".//{http://www.w3.org/2000/svg}path"):
        raise ValueError("Freestyle SVGに輪郭線がありません")

    root.set("width", f"{page_width_mm:g}mm")
    root.set("height", f"{page_height_mm:g}mm")
    root.set("viewBox", f"0 0 {pixel_width:g} {pixel_height:g}")
    namespace = "http://www.w3.org/2000/svg"
    rect = ET.Element(f"{{{namespace}}}rect", {
        "width": f"{pixel_width:g}",
        "height": f"{pixel_height:g}",
        "fill": "white",
    })
    root.insert(0, rect)

    if calibration_line:
        px_per_mm_x = pixel_width / page_width_mm
        px_per_mm_y = pixel_height / page_height_mm
        x1 = PAGE_MARGIN_MM * px_per_mm_x
        x2 = (PAGE_MARGIN_MM + 50.0) * px_per_mm_x
        y = (page_height_mm - PAGE_MARGIN_MM - 5.0) * px_per_mm_y
        half_tick = 2.5 * px_per_mm_y
        group = ET.SubElement(root, f"{{{namespace}}}g", {
            "id": "calibration-line",
            "fill": "none",
            "stroke": "black",
            "stroke-width": f"{0.25 * px_per_mm_x:g}",
        })
        ET.SubElement(group, f"{{{namespace}}}path", {
            "d": f"M {x1:g},{y:g} H {x2:g} M {x1:g},{y - half_tick:g} V {y + half_tick:g} M {x2:g},{y - half_tick:g} V {y + half_tick:g}",
        })

    return ET.tostring(root, encoding="unicode", xml_declaration=True)


if bpy is not None:
    from mathutils import Matrix, Vector
    from bpy.props import BoolProperty, EnumProperty, PointerProperty, StringProperty
    from bpy_extras.io_utils import ExportHelper

    DIRECTIONS = {
        "TOP": (Vector((0, 0, 1)), Vector((0, 1, 0))),
        "BOTTOM": (Vector((0, 0, -1)), Vector((0, -1, 0))),
        "FRONT": (Vector((0, -1, 0)), Vector((0, 0, 1))),
        "BACK": (Vector((0, 1, 0)), Vector((0, 0, 1))),
        "LEFT": (Vector((-1, 0, 0)), Vector((0, 0, 1))),
        "RIGHT": (Vector((1, 0, 0)), Vector((0, 0, 1))),
    }

    def projected_bounds(obj, view_direction, view_up):
        view_right = view_up.cross(view_direction).normalized()
        points = [obj.matrix_world @ vertex.co for vertex in obj.data.vertices]
        if not points:
            raise ValueError("対象メッシュに頂点がありません")
        x_values = [point.dot(view_right) for point in points]
        y_values = [point.dot(view_up) for point in points]
        z_values = [point.dot(view_direction) for point in points]
        return view_right, (
            (min(x_values), max(x_values)),
            (min(y_values), max(y_values)),
            (min(z_values), max(z_values)),
        )

    def svg_exporter_available(scene):
        return (
            hasattr(scene, "svg_export")
            and hasattr(scene.svg_export, "use_svg_export")
            and hasattr(scene.render, "use_freestyle")
        )

    def render_template(context, source, projection, orientation, calibration_line, filepath):
        scale_length = context.scene.unit_settings.scale_length
        mm_per_bu = millimeters_per_blender_unit(scale_length)
        page_width_mm, page_height_mm = page_dimensions(orientation)
        view_direction, view_up = DIRECTIONS[projection]
        evaluated = source.evaluated_get(context.evaluated_depsgraph_get())
        right, bounds = projected_bounds(evaluated, view_direction, view_up)
        (min_x, max_x), (min_y, max_y), (min_z, max_z) = bounds
        width_mm = (max_x - min_x) * mm_per_bu
        height_mm = (max_y - min_y) * mm_per_bu
        if not fits_a4(width_mm, height_mm, orientation, calibration_line):
            raise ValueError("投影形状がA4に収まりません。縮小せず出力を中止しました")

        resolution_x, resolution_y = render_resolution(orientation)
        pixel_per_mm_y = resolution_y / page_height_mm
        available_bottom = PAGE_MARGIN_MM + (CALIBRATION_BAND_MM if calibration_line else 0.0)
        available_top = page_height_mm - PAGE_MARGIN_MM
        content_center_y_mm = (available_bottom + available_top) / 2 - page_height_mm / 2
        center_x = (min_x + max_x) / 2
        center_y = (min_y + max_y) / 2 - content_center_y_mm / mm_per_bu
        center_z = (min_z + max_z) / 2
        target = right * center_x + view_up * center_y + view_direction * center_z
        depth = max(max_z - min_z, (max_x - min_x), (max_y - min_y), 1.0)
        camera_distance = depth * 2.0

        temp_scene = bpy.data.scenes.new("Drill Template Temporary")
        temp_mesh = None
        temp_object = None
        camera_data = None
        camera_object = None
        temp_obj_eval = None
        try:
            depsgraph = context.evaluated_depsgraph_get()
            temp_obj_eval = source.evaluated_get(depsgraph)
            evaluated_mesh = temp_obj_eval.to_mesh(preserve_all_data_layers=True, depsgraph=depsgraph)
            temp_mesh = evaluated_mesh.copy()
            temp_obj_eval.to_mesh_clear()
            temp_obj_eval = None
            if not temp_mesh.polygons:
                raise ValueError("対象メッシュに面がありません")
            temp_object = bpy.data.objects.new(source.name, temp_mesh)
            temp_scene.collection.objects.link(temp_object)
            temp_object.matrix_world = evaluated.matrix_world.copy()

            camera_data = bpy.data.cameras.new("Drill Template Camera")
            camera_data.type = "ORTHO"
            sensor_fit, ortho_scale_bu = orthographic_page_settings(
                resolution_x,
                resolution_y,
                page_width_mm,
                page_height_mm,
                mm_per_bu,
            )
            camera_data.sensor_fit = sensor_fit
            camera_data.ortho_scale = ortho_scale_bu
            camera_data.clip_start = 0.001
            camera_data.clip_end = camera_distance * 3.0 + depth
            camera_object = bpy.data.objects.new("Drill Template Camera", camera_data)
            temp_scene.collection.objects.link(camera_object)
            rotation = Matrix((right, view_up, view_direction)).transposed().to_4x4()
            rotation.translation = target + view_direction * camera_distance
            camera_object.matrix_world = rotation
            temp_scene.camera = camera_object

            apply_freestyle_render_engine(temp_scene)
            temp_scene.render.use_freestyle = True
            temp_scene.render.resolution_x = resolution_x
            temp_scene.render.resolution_y = resolution_y
            temp_scene.render.resolution_percentage = 100
            temp_scene.render.pixel_aspect_x = 1.0
            temp_scene.render.pixel_aspect_y = 1.0
            temp_scene.render.film_transparent = True
            view_layers = temp_scene.view_layers
            view_layer = resolve_view_layer(view_layers)
            if view_layer is None:
                view_layer = view_layers.new("Drill Template")
            freestyle = view_layer.freestyle_settings
            freestyle.mode = "EDITOR"
            if ensure_freestyle_lineset(len(freestyle.linesets)) is None:
                lineset = freestyle.linesets.new("Drill Template")
            else:
                lineset = freestyle.linesets[0]
            for edge_type in ("silhouette", "contour", "external_contour", "crease", "border"):
                setattr(lineset, f"select_{edge_type}", True)
            linestyle = lineset.linestyle
            linestyle.color = (0.0, 0.0, 0.0)
            linestyle.thickness = LINE_WIDTH_MM * resolution_x / page_width_mm
            linestyle.use_export_strokes = True

            if not hasattr(temp_scene, "svg_export"):
                raise RuntimeError(
                    "一時シーンでFreestyle SVG Exporterが利用できません。"
                    "拡張が有効か確認してください"
                )
            temp_scene.svg_export.use_svg_export = True
            temp_scene.svg_export.mode = "FRAME"
            temp_scene.svg_export.object_fill = False
            temp_scene.svg_export.split_at_invisible = True

            with tempfile.TemporaryDirectory(prefix="drill-template-") as temp_dir:
                temp_scene.render.filepath = os.path.join(temp_dir, "template")
                with bpy.context.temp_override(scene=temp_scene, view_layer=view_layer):
                    bpy.ops.render.render(scene=temp_scene.name, write_still=False)
                generated_svg = temp_scene.render.filepath + f"{temp_scene.frame_current:04d}.svg"
                if not os.path.isfile(generated_svg):
                    raise RuntimeError("SVGが生成されませんでした。Freestyle SVG Exporterの設定を確認してください")
                with open(generated_svg, "r", encoding="utf-8") as svg_file:
                    svg_text = svg_file.read()
                normalized_svg = normalize_svg(svg_text, page_width_mm, page_height_mm, calibration_line)
                output_dir = os.path.dirname(os.path.abspath(filepath))
                temp_output = None
                try:
                    with tempfile.NamedTemporaryFile(
                        mode="w", encoding="utf-8", dir=output_dir,
                        prefix=".drill-template-", suffix=".svg", delete=False,
                    ) as output_file:
                        temp_output = output_file.name
                        output_file.write(normalized_svg)
                    os.replace(temp_output, filepath)
                finally:
                    if temp_output and os.path.exists(temp_output):
                        os.unlink(temp_output)
        finally:
            if temp_obj_eval is not None:
                temp_obj_eval.to_mesh_clear()
            bpy.data.scenes.remove(temp_scene)
            if temp_object is not None and temp_object.name in bpy.data.objects:
                bpy.data.objects.remove(temp_object, do_unlink=True)
            if temp_mesh is not None and temp_mesh.name in bpy.data.meshes:
                bpy.data.meshes.remove(temp_mesh)
            if camera_object is not None and camera_object.name in bpy.data.objects:
                bpy.data.objects.remove(camera_object, do_unlink=True)
            if camera_data is not None and camera_data.name in bpy.data.cameras:
                bpy.data.cameras.remove(camera_data)


    class DRILL_TEMPLATE_PG_settings(bpy.types.PropertyGroup):
        projection: EnumProperty(
            name="Projection",
            items=[(key, key.title(), "") for key in DIRECTIONS],
            default="TOP",
        )
        orientation: EnumProperty(
            name="Orientation",
            items=[("PORTRAIT", "Portrait", ""), ("LANDSCAPE", "Landscape", "")],
            default="PORTRAIT",
        )
        calibration_line: BoolProperty(name="Calibration Line", default=True)


    class DRILL_TEMPLATE_OT_export(bpy.types.Operator, ExportHelper):
        bl_idname = "drill_template.export_svg"
        bl_label = "Export SVG"
        bl_options = {"REGISTER"}
        filename_ext = ".svg"

        filter_glob: StringProperty(default="*.svg", options={"HIDDEN"})

        def invoke(self, context, event):
            target = context.view_layer.objects.active
            if target is not None:
                settings = context.window_manager.drill_template_settings
                self.filepath = bpy.path.abspath(f"//{bpy.path.clean_name(target.name)}_{settings.projection.lower()}.svg")
            return ExportHelper.invoke(self, context, event)

        def execute(self, context):
            target = context.view_layer.objects.active
            if target is None or target.type != "MESH" or not target.select_get():
                self.report({"ERROR"}, "選択中のアクティブなメッシュを指定してください")
                return {"CANCELLED"}
            if not svg_exporter_available(context.scene):
                self.report({"ERROR"}, "Freestyle SVG Exporterをインストールして有効にしてください")
                return {"CANCELLED"}
            settings = context.window_manager.drill_template_settings
            try:
                render_template(
                    context, target, settings.projection, settings.orientation,
                    settings.calibration_line,
                    bpy.path.abspath(bpy.path.ensure_ext(self.filepath, ".svg")),
                )
            except Exception as exc:
                self.report({"ERROR"}, str(exc))
                return {"CANCELLED"}
            self.report({"INFO"}, "原寸SVGを出力しました")
            return {"FINISHED"}


    class DRILL_TEMPLATE_PT_panel(bpy.types.Panel):
        bl_label = "Drill Template"
        bl_idname = "DRILL_TEMPLATE_PT_panel"
        bl_space_type = "VIEW_3D"
        bl_region_type = "UI"
        bl_category = "Drill Template"

        def draw(self, context):
            layout = self.layout
            settings = context.window_manager.drill_template_settings
            target = context.view_layer.objects.active
            layout.label(text=f"Target: {target.name if target and target.select_get() else 'None'}")
            layout.prop(settings, "projection")
            layout.label(text="Paper: A4")
            layout.prop(settings, "orientation")
            layout.label(text="Scale: 1:1 (fixed)")
            layout.prop(settings, "calibration_line")
            layout.operator(DRILL_TEMPLATE_OT_export.bl_idname, icon="EXPORT")


    CLASSES = (DRILL_TEMPLATE_PG_settings, DRILL_TEMPLATE_OT_export, DRILL_TEMPLATE_PT_panel)

    def register():
        for cls in CLASSES:
            bpy.utils.register_class(cls)
        bpy.types.WindowManager.drill_template_settings = PointerProperty(type=DRILL_TEMPLATE_PG_settings)


    def unregister():
        del bpy.types.WindowManager.drill_template_settings
        for cls in reversed(CLASSES):
            bpy.utils.unregister_class(cls)


if __name__ == "__main__" and bpy is not None:
    register()
