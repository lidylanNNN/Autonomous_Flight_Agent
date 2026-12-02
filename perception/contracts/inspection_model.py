'''检测失败码与媒体引用字段。'''
_MEDIA_FIELDS = ('photo_id', 'image_path', 'metadata_path', 'sha256')
_BUDGET_S = 5.0

class InspectError(RuntimeError):
    '''携带契约失败码，不交付部分检测结果。'''
