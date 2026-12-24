using UnityEngine;
using static UnityEngine.Mathf;
#if ENABLE_INPUT_SYSTEM && !ENABLE_LEGACY_INPUT_MANAGER
using UnityEngine.InputSystem;
#endif

namespace BayLab
{
    // This controller is never instantiated by a capture job. Mouse drag
    // uses relative positions without grabbing the cursor or hiding it.
    internal sealed class Preview
    {
        bool held;
        Vector2 pointer;
        Vector3 velocity;
        float yaw, pitch;
        public bool Free { get; private set; }
        public bool Paused { get; private set; }
        public int Step { get; private set; }
        public Vector3 Eye { get; private set; }
        public Vector3 Direction { get; private set; }
        public float Fov { get; private set; }
        public float Seconds { get; private set; }

        static float Axis(bool positive, bool negative) => (positive ? 1 : 0) - (negative ? 1 : 0);

        public void Poll(Camera camera, float seconds)
        {
            Step = 0;
#if ENABLE_LEGACY_INPUT_MANAGER
            Step = Input.GetKeyDown(KeyCode.RightArrow) ? 1 : Input.GetKeyDown(KeyCode.LeftArrow) ? -1 : 0;
            bool reset = Input.GetKeyDown(KeyCode.R);
            bool pause = Input.GetKeyDown(KeyCode.Space);
            bool escape = Input.GetKeyDown(KeyCode.Escape);
            bool fast = Input.GetKey(KeyCode.LeftShift);
            bool slow = Input.GetKey(KeyCode.LeftControl);
            bool drag = Input.GetMouseButton(1);
            Vector2 cursor = Input.mousePosition;
            float zoom = Input.mouseScrollDelta.y;
            var axis = new Vector3(
                Axis(Input.GetKey(KeyCode.D), Input.GetKey(KeyCode.A)),
                Axis(Input.GetKey(KeyCode.E), Input.GetKey(KeyCode.Q)),
                Axis(Input.GetKey(KeyCode.W), Input.GetKey(KeyCode.S)));
#elif ENABLE_INPUT_SYSTEM
            var keyboard = Keyboard.current;
            var mouse = Mouse.current;
            if (keyboard == null || mouse == null) return;
            Step = keyboard.rightArrowKey.wasPressedThisFrame ? 1 : keyboard.leftArrowKey.wasPressedThisFrame ? -1 : 0;
            bool reset = keyboard.rKey.wasPressedThisFrame;
            bool pause = keyboard.spaceKey.wasPressedThisFrame;
            bool escape = keyboard.escapeKey.wasPressedThisFrame;
            bool fast = keyboard.leftShiftKey.isPressed;
            bool slow = keyboard.leftCtrlKey.isPressed;
            bool drag = mouse.rightButton.isPressed;
            Vector2 cursor = mouse.position.ReadValue();
            float zoom = Sign(mouse.scroll.y.ReadValue()) * Clamp01(Abs(mouse.scroll.y.ReadValue()));
            var axis = new Vector3(
                Axis(keyboard.dKey.isPressed, keyboard.aKey.isPressed),
                Axis(keyboard.eKey.isPressed, keyboard.qKey.isPressed),
                Axis(keyboard.wKey.isPressed, keyboard.sKey.isPressed));
#endif
#if ENABLE_LEGACY_INPUT_MANAGER || ENABLE_INPUT_SYSTEM
            if (escape && !Application.isEditor) Application.Quit();
            if (pause) Paused = !Paused;
            Vector2 turn = drag && held ? cursor - pointer : Vector2.zero;
            pointer = cursor;
            held = drag;
            if (reset || Step != 0)
            {
                if (Step != 0) Paused = true;
                Free = false;
                return;
            }
            if (!Free)
            {
                if (axis.sqrMagnitude < .01f && turn.sqrMagnitude < .01f && Abs(zoom) < .01f) return;
                Free = true;
                Eye = camera.transform.position;
                Fov = camera.fieldOfView;
                Seconds = seconds;
                velocity = Vector3.zero;
                var initial = camera.transform.eulerAngles;
                yaw = initial.y;
                pitch = DeltaAngle(0, initial.x);
            }
            if (!Paused) Seconds += 1f / Stage.Fps;
            Fov = Clamp(Fov - 2.3f * zoom, 17, 94);
            float sensitivity = Fov / Max(200f, Screen.height);
            yaw += turn.x * sensitivity;
            pitch = Clamp(pitch - turn.y * sensitivity, -88, 88);
            var q = Quaternion.Euler(pitch, yaw, 0);
            Direction = q * Vector3.forward;
            var travel = q * new Vector3(axis.x, 0, axis.z) + Vector3.up * axis.y;
            float speed = slow ? 2.1f : fast ? 63 : 14;
            velocity = Vector3.Lerp(velocity, Vector3.ClampMagnitude(travel, 1) * speed, .28f);
            var next = Eye + velocity / Stage.Fps;
            next.y = Clamp(next.y, Stage.Sea + .67f, 2600);
            Eye = next;
#endif
        }
    }
}
