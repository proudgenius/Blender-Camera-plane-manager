bl_info = {
    "name": "Camera Plane Manager",
    "author": "Cristian Omar Jimenez",
    "version": (1, 2, 0),
    "blender": (4, 0, 0),
    "location": "Properties > Object > Camera Plane Manager",
    "description": "Import and manage camera-aligned image planes with distance controls",
    "warning": "",
    "doc_url": "https://github.com/proudgenius/Blender-Camera-plane-manager",
    "category": "Camera",
}

import bpy
from bpy_extras.io_utils import ImportHelper
from bpy.props import (
    BoolProperty,
    CollectionProperty,
    EnumProperty,
    FloatProperty,
    PointerProperty,
    StringProperty,
)
from mathutils import Vector

# "Import Images as Planes" became a built-in operator in Blender 4.2.
# Before that it was a bundled add-on with a different operator name.
IMPORT_IS_BUILTIN = bpy.app.version >= (4, 2, 0)
LEGACY_IMPORT_ADDON = "io_import_images_as_planes"

# Custom-property names used by version 1.1.0 and earlier.
LEGACY_DISTANCE_KEY = "camera_plane_distance"
LEGACY_SCALE_KEY = "camera_plane_scale"
LEGACY_EMPTY_KEY = "distance_empty"

# Frame width at the plane's depth. Orthographic cameras have a fixed width.
FRAME_WIDTH_EXPR = "(ortho if cam_type == 1 else tan(FOV / 2) * distance * 2)"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def ensure_import_addon_enabled():
    """Enable the bundled 'Import Images as Planes' add-on (Blender 4.0 / 4.1 only)."""
    if IMPORT_IS_BUILTIN:
        return
    import addon_utils
    _default, loaded = addon_utils.check(LEGACY_IMPORT_ADDON)
    if not loaded:
        addon_utils.enable(LEGACY_IMPORT_ADDON, default_set=True)


def tag_plane_update(self, context):
    """Make sure the plane's drivers re-evaluate when a value is changed from a script."""
    self.update_tag(refresh={'OBJECT'})


def is_camera_plane(obj):
    """True for planes created (or upgraded) by this version of the add-on."""
    return (
        obj is not None
        and obj.parent is not None
        and obj.parent.type == 'CAMERA'
        and obj.is_camera_plane
    )


def is_legacy_camera_plane(obj):
    """True for planes created by version 1.1.0 or earlier that need upgrading."""
    return (
        obj is not None
        and obj.parent is not None
        and obj.parent.type == 'CAMERA'
        and not obj.is_camera_plane
        and LEGACY_DISTANCE_KEY in obj.keys()
    )


def camera_planes(cam):
    """All managed planes parented to a camera, nearest first."""
    planes = [child for child in cam.children if is_camera_plane(child)]
    planes.sort(key=lambda p: p.camera_plane_distance)
    return planes


def camera_depth_scale(cam):
    """World-space length of one unit along the camera's view axis."""
    scale = abs(cam.matrix_world.to_scale().z)
    return scale if scale > 1e-6 else 1.0


def remove_drivers(obj, data_paths):
    """Remove every driver on obj whose data path is in data_paths."""
    anim = obj.animation_data
    if anim is None:
        return
    for fcurve in list(anim.drivers):
        if fcurve.data_path in data_paths:
            anim.drivers.remove(fcurve)


def add_prop_variable(driver, name, target_id, data_path):
    var = driver.variables.new()
    var.name = name
    var.type = 'SINGLE_PROP'
    var.targets[0].id = target_id
    var.targets[0].data_path = data_path
    return var


def add_frame_width_variables(driver, plane, cam):
    """Variables used by FRAME_WIDTH_EXPR."""
    add_prop_variable(driver, "distance", plane, "camera_plane_distance")
    add_prop_variable(driver, "FOV", cam, "data.angle")
    add_prop_variable(driver, "ortho", cam, "data.ortho_scale")
    add_prop_variable(driver, "cam_type", cam, "data.type")


def setup_plane_drivers(plane, cam):
    """(Re)create the location and scale drivers that keep a plane fitted to the camera."""
    remove_drivers(plane, {"location", "scale"})

    # X / Y location follow the camera's lens shift
    for axis, shift_path in enumerate(("data.shift_x", "data.shift_y")):
        driver = plane.driver_add("location", axis).driver
        driver.type = 'SCRIPTED'
        add_frame_width_variables(driver, plane, cam)
        add_prop_variable(driver, "shift", cam, shift_path)
        driver.expression = FRAME_WIDTH_EXPR + " * shift"

    # Z location is the distance from the camera
    driver = plane.driver_add("location", 2).driver
    driver.type = 'SCRIPTED'
    add_prop_variable(driver, "distance", plane, "camera_plane_distance")
    driver.expression = "-distance"

    # X / Y scale keep the plane filling the frame at any distance
    for axis in range(2):
        driver = plane.driver_add("scale", axis).driver
        driver.type = 'SCRIPTED'
        add_frame_width_variables(driver, plane, cam)
        add_prop_variable(driver, "scale", plane, "camera_plane_scale")
        driver.expression = FRAME_WIDTH_EXPR + " * scale / 100.0"


def setup_distance_driver(plane, cam, empty):
    """Drive the plane's distance from the world-space distance between camera and empty."""
    remove_drivers(plane, {"camera_plane_distance"})

    driver = plane.driver_add("camera_plane_distance").driver
    driver.type = 'SCRIPTED'

    # Straight-line distance between the two objects, in world space
    var = driver.variables.new()
    var.name = "dist"
    var.type = 'LOC_DIFF'
    var.targets[0].id = cam
    var.targets[0].transform_space = 'WORLD_SPACE'
    var.targets[1].id = empty
    var.targets[1].transform_space = 'WORLD_SPACE'

    # The plane lives in camera space, so compensate for a scaled camera
    var = driver.variables.new()
    var.name = "cam_scale"
    var.type = 'TRANSFORMS'
    var.targets[0].id = cam
    var.targets[0].transform_type = 'SCALE_Z'
    var.targets[0].transform_space = 'WORLD_SPACE'

    driver.expression = "dist / max(abs(cam_scale), 0.000001)"


def create_distance_empty(plane, cam):
    """Create an empty in front of the camera that controls the plane's distance."""
    empty = bpy.data.objects.new(f"{plane.name}_distance", None)
    empty.empty_display_type = 'PLAIN_AXES'
    empty.empty_display_size = 0.5

    # Start on the camera's view axis, exactly where the plane currently sits
    world_distance = plane.camera_plane_distance * camera_depth_scale(cam)
    view_dir = (cam.matrix_world.to_3x3() @ Vector((0.0, 0.0, -1.0))).normalized()
    empty.location = cam.matrix_world.translation + view_dir * world_distance

    for coll in cam.users_collection:
        coll.objects.link(empty)

    plane.camera_plane_empty = empty
    setup_distance_driver(plane, cam, empty)
    return empty


def remove_distance_empty(plane):
    """Remove the distance empty and its driver, keeping the current distance."""
    empty = plane.camera_plane_empty
    cam = plane.parent

    # Work out the distance before the driver goes away, so the plane stays put
    distance = plane.camera_plane_distance
    if empty is not None and cam is not None:
        world_distance = (empty.matrix_world.translation - cam.matrix_world.translation).length
        distance = world_distance / camera_depth_scale(cam)

    remove_drivers(plane, {"camera_plane_distance"})
    plane.camera_plane_empty = None
    if empty is not None:
        bpy.data.objects.remove(empty, do_unlink=True)
    plane.camera_plane_distance = distance


# ---------------------------------------------------------------------------
# Operators
# ---------------------------------------------------------------------------

class CAMERA_OT_Simple_Camera_Plane(bpy.types.Operator, ImportHelper):
    """Import images as camera-aligned planes"""
    bl_idname = "camera.simple_camera_plane"
    bl_label = "Import Camera Plane"
    bl_options = {'REGISTER', 'UNDO'}

    # File selection properties
    files: CollectionProperty(
        type=bpy.types.OperatorFileListElement,
        options={'HIDDEN', 'SKIP_SAVE'}
    )
    directory: StringProperty(
        maxlen=1024,
        subtype='DIR_PATH',
        options={'HIDDEN', 'SKIP_SAVE'}
    )

    # File filter properties
    filter_image: BoolProperty(default=True, options={'HIDDEN', 'SKIP_SAVE'})
    filter_movie: BoolProperty(default=True, options={'HIDDEN', 'SKIP_SAVE'})
    filter_folder: BoolProperty(default=True, options={'HIDDEN', 'SKIP_SAVE'})

    distance: FloatProperty(
        name='Distance',
        description='Distance from camera to the first plane',
        default=10.0,
        soft_max=1000,
        min=0,
        subtype='DISTANCE',
        unit='LENGTH'
    )

    spacing: FloatProperty(
        name='Spacing',
        description='Extra distance added for each additional image, so several '
                    'images imported together are layered in depth',
        default=1.0,
        soft_max=100,
        min=0,
        subtype='DISTANCE',
        unit='LENGTH'
    )

    scale: FloatProperty(
        name='Scale',
        description='Size of the plane relative to the camera frame',
        default=100.0,
        soft_min=0,
        soft_max=500,
        min=0,
        subtype='PERCENTAGE'
    )

    shader: EnumProperty(
        name='Shader',
        description='Material used for the imported planes',
        items=(
            ('SHADELESS', "Shadeless", "Show the image unaffected by scene lighting"),
            ('EMISSION', "Emission", "Emit the image as light"),
            ('PRINCIPLED', "Principled", "Shade the image with scene lighting"),
        ),
        default='SHADELESS'
    )

    use_transparency: BoolProperty(
        name='Use Alpha',
        description="Use the image's alpha channel for transparency",
        default=True
    )

    use_empty_control: BoolProperty(
        name='Use Empty for Distance',
        description='Create an empty object to control distance visually',
        default=False
    )

    @classmethod
    def poll(cls, context):
        if context.active_object is not None and context.active_object.type == 'CAMERA':
            return True
        cls.poll_message_set("Active object must be a camera")
        return False

    def import_plane(self, context, filename):
        """Run Blender's image-as-plane importer and return the new object."""
        settings = dict(
            files=[{"name": filename}],
            directory=self.directory,
            shader=self.shader,
            use_transparency=self.use_transparency,
            overwrite_material=False,
        )
        if IMPORT_IS_BUILTIN:
            bpy.ops.image.import_as_mesh_planes(**settings)
        else:
            ensure_import_addon_enabled()
            bpy.ops.import_image.to_plane(**settings)
        return context.active_object

    def execute(self, context):
        cam = context.active_object
        filenames = [f.name for f in self.files if f.name]
        if not filenames:
            self.report({'ERROR'}, "No image files selected")
            return {'CANCELLED'}

        imported = []
        for index, filename in enumerate(filenames):
            try:
                plane = self.import_plane(context, filename)
            except RuntimeError as error:
                self.report({'WARNING'}, f"Could not import {filename}: {error}")
                context.view_layer.objects.active = cam
                continue
            if plane is None or plane == cam or plane.type != 'MESH':
                self.report({'WARNING'}, f"Could not import {filename}")
                context.view_layer.objects.active = cam
                continue

            # Move plane to the camera's collections
            for coll in plane.users_collection:
                coll.objects.unlink(plane)
            for coll in cam.users_collection:
                coll.objects.link(plane)

            # Normalize the mesh to a width of 1 so the scale driver sets its real size
            width = max(v.co.x for v in plane.data.vertices) - min(v.co.x for v in plane.data.vertices)
            if width > 0:
                for v in plane.data.vertices:
                    v.co /= width
                plane.data.update()

            # Sit the plane directly in camera space
            plane.parent = cam
            plane.matrix_parent_inverse.identity()
            plane.location = (0.0, 0.0, 0.0)
            plane.rotation_euler = (0.0, 0.0, 0.0)
            plane.scale = (1.0, 1.0, 1.0)
            plane.show_wire = True
            plane.lock_location = (True,) * 3
            plane.lock_rotation = (True,) * 3
            plane.lock_scale = (True,) * 3

            plane.is_camera_plane = True
            plane.camera_plane_distance = self.distance + index * self.spacing
            plane.camera_plane_scale = self.scale
            setup_plane_drivers(plane, cam)

            if self.use_empty_control:
                create_distance_empty(plane, cam)

            imported.append(plane)
            context.view_layer.objects.active = cam

        if not imported:
            return {'CANCELLED'}

        # Leave the new planes selected, with the last one active
        for obj in context.selected_objects:
            obj.select_set(False)
        for plane in imported:
            plane.select_set(True)
        context.view_layer.objects.active = imported[-1]

        self.report({'INFO'}, f"Imported {len(imported)} camera plane(s)")
        return {'FINISHED'}


class CAMERA_OT_Add_Empty_Control(bpy.types.Operator):
    """Add an empty object to control the plane's distance"""
    bl_idname = "camera.add_empty_control"
    bl_label = "Add Empty Control"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        if not is_camera_plane(obj):
            cls.poll_message_set("Active object must be a camera plane")
            return False
        return obj.camera_plane_empty is None

    def execute(self, context):
        plane = context.active_object
        create_distance_empty(plane, plane.parent)
        return {'FINISHED'}


class CAMERA_OT_Remove_Empty_Control(bpy.types.Operator):
    """Remove the empty object controlling the plane's distance"""
    bl_idname = "camera.remove_empty_control"
    bl_label = "Remove Empty Control"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        if not is_camera_plane(obj):
            cls.poll_message_set("Active object must be a camera plane")
            return False
        return obj.camera_plane_empty is not None

    def execute(self, context):
        remove_distance_empty(context.active_object)
        return {'FINISHED'}


class CAMERA_OT_Upgrade_Camera_Plane(bpy.types.Operator):
    """Rebuild a plane made with an older version of the add-on so its controls work again"""
    bl_idname = "camera.upgrade_camera_plane"
    bl_label = "Upgrade Camera Plane"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return is_legacy_camera_plane(context.active_object)

    def execute(self, context):
        plane = context.active_object
        cam = plane.parent

        # Read the old values before touching anything
        distance = float(plane.get(LEGACY_DISTANCE_KEY, 10.0))
        scale = float(plane.get(LEGACY_SCALE_KEY, 100.0))
        empty = plane.get(LEGACY_EMPTY_KEY)
        if not isinstance(empty, bpy.types.Object):
            empty = None

        remove_drivers(plane, {
            "location",
            "scale",
            "camera_plane_distance",
            f'["{LEGACY_DISTANCE_KEY}"]',
        })
        for key in (LEGACY_DISTANCE_KEY, LEGACY_SCALE_KEY, LEGACY_EMPTY_KEY):
            if key in plane.keys():
                del plane[key]

        plane.is_camera_plane = True
        plane.camera_plane_distance = distance
        plane.camera_plane_scale = scale
        setup_plane_drivers(plane, cam)

        if empty is not None:
            plane.camera_plane_empty = empty
            setup_distance_driver(plane, cam, empty)

        self.report({'INFO'}, f"Upgraded {plane.name}")
        return {'FINISHED'}


class CAMERA_OT_Select_Plane_Object(bpy.types.Operator):
    """Select this object and make it active"""
    bl_idname = "camera.select_plane_object"
    bl_label = "Select"
    bl_options = {'REGISTER', 'UNDO'}

    object_name: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    def execute(self, context):
        obj = context.view_layer.objects.get(self.object_name)
        if obj is None:
            self.report({'WARNING'}, f"{self.object_name} is not in the current view layer")
            return {'CANCELLED'}
        for other in context.selected_objects:
            other.select_set(False)
        try:
            obj.select_set(True)
        except RuntimeError:
            self.report({'WARNING'}, f"{obj.name} is hidden and cannot be selected")
            return {'CANCELLED'}
        context.view_layer.objects.active = obj
        return {'FINISHED'}


# ---------------------------------------------------------------------------
# Panel
# ---------------------------------------------------------------------------

class CAMERA_PT_Simple_Camera_Plane(bpy.types.Panel):
    """Panel for camera plane operations"""
    bl_label = "Camera Plane Manager"
    bl_space_type = 'PROPERTIES'
    bl_region_type = 'WINDOW'
    bl_context = "object"

    @classmethod
    def poll(cls, context):
        # Only show panel for cameras or camera-aligned planes
        obj = context.active_object
        if obj is None:
            return False
        return obj.type == 'CAMERA' or is_camera_plane(obj) or is_legacy_camera_plane(obj)

    def draw(self, context):
        obj = context.active_object
        if obj.type == 'CAMERA':
            self.draw_camera(obj)
        elif is_legacy_camera_plane(obj):
            self.draw_legacy_plane()
        else:
            self.draw_plane(obj)

    def draw_camera(self, cam):
        layout = self.layout
        layout.operator("camera.simple_camera_plane", icon='FILE_IMAGE')

        planes = camera_planes(cam)
        if not planes:
            return

        layout.label(text="Planes (nearest first)")
        col = layout.column(align=True)
        for plane in planes:
            row = col.row(align=True)
            op = row.operator("camera.select_plane_object", text=plane.name, icon='IMAGE_PLANE')
            op.object_name = plane.name
            row.prop(plane, "camera_plane_distance", text="")
            row.prop(plane, "hide_viewport", text="", emboss=False)
            row.prop(plane, "hide_render", text="", emboss=False)

    def draw_legacy_plane(self):
        layout = self.layout
        col = layout.column()
        col.label(text="Made with an older version of the add-on.", icon='INFO')
        col.operator("camera.upgrade_camera_plane", icon='FILE_REFRESH')

    def draw_plane(self, plane):
        layout = self.layout
        empty = plane.camera_plane_empty

        col = layout.column(align=True)
        col.use_property_split = True
        col.use_property_decorate = False
        col.prop(plane, "camera_plane_distance")
        col.prop(plane, "camera_plane_scale")

        layout.separator()

        if empty is not None:
            row = layout.row(align=True)
            op = row.operator("camera.select_plane_object", text="Select Empty", icon='EMPTY_AXIS')
            op.object_name = empty.name
            row.operator("camera.remove_empty_control", text="Remove Empty Control", icon='X')
        else:
            layout.operator("camera.add_empty_control", icon='EMPTY_AXIS')

        op = layout.operator("camera.select_plane_object", text="Select Camera", icon='CAMERA_DATA')
        op.object_name = plane.parent.name


# ---------------------------------------------------------------------------
# Registration
# ---------------------------------------------------------------------------

classes = (
    CAMERA_OT_Simple_Camera_Plane,
    CAMERA_OT_Add_Empty_Control,
    CAMERA_OT_Remove_Empty_Control,
    CAMERA_OT_Upgrade_Camera_Plane,
    CAMERA_OT_Select_Plane_Object,
    CAMERA_PT_Simple_Camera_Plane,
)


def register():
    ensure_import_addon_enabled()

    bpy.types.Object.is_camera_plane = BoolProperty(
        name="Is Camera Plane",
        description="This object is a plane managed by Camera Plane Manager",
        default=False,
        options={'HIDDEN'}
    )

    bpy.types.Object.camera_plane_distance = FloatProperty(
        name="Distance",
        description="Distance from the camera",
        default=10.0,
        min=0,
        soft_max=1000,
        subtype='DISTANCE',
        unit='LENGTH',
        update=tag_plane_update
    )

    bpy.types.Object.camera_plane_scale = FloatProperty(
        name="Scale",
        description="Size of the plane relative to the camera frame",
        default=100.0,
        min=0,
        soft_max=500,
        subtype='PERCENTAGE',
        update=tag_plane_update
    )

    bpy.types.Object.camera_plane_empty = PointerProperty(
        name="Distance Empty",
        description="Empty object that controls this plane's distance",
        type=bpy.types.Object
    )

    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)

    del bpy.types.Object.camera_plane_empty
    del bpy.types.Object.camera_plane_scale
    del bpy.types.Object.camera_plane_distance
    del bpy.types.Object.is_camera_plane


if __name__ == "__main__":
    register()
