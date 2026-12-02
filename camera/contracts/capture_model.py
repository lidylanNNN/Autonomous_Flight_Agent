'''相机失败码，不包含 ROS 生命周期。'''
class CaptureError(RuntimeError):
    '''携带拍照契约规定的失败码。'''
