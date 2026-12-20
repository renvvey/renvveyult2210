from types import SimpleNamespace
import numpy as np
from roop.ProcessMgr import ProcessMgr

def test_photo():
    m = ProcessMgr.__new__(ProcessMgr)
    m.options = SimpleNamespace(show_face_area_overlay=False, blend_ratio=.5)
    for n in (128,256,384,512,640):
        img = np.random.default_rng(42).integers(0,256,(n,n,3),dtype=np.uint8)
        tiles = m.implode_pixel_boost(img,128,n//128)
        assert np.array_equal(m.explode_pixel_boost(tiles,128,n//128,n), img)
        face = np.full((512,512,3),200,np.uint8)
        out = m.paste_upscale(face,face,np.eye(2,3),np.zeros_like(img),512/n,[0,0,0,0,10])
        assert out[n//2,n//2].min()==200 and out[0,0].max()==0
    assert m.normalize_swap_frame(np.array([[[-.1]],[[.5]],[[1.1]]])).tolist()==[[[255,128,0]]]

def test_occlusions():
    from unittest.mock import patch
    from roop.face_util import arcface_dst
    m = ProcessMgr.__new__(ProcessMgr)
    m.options = SimpleNamespace(show_face_area_overlay=False, blend_ratio=1,
        restore_original_mouth=False, masking_text='', show_face_masking=False,
        subsample_size=256, num_swap_steps=1)
    m.face_masks = {}
    m.input_face_datas = [SimpleNamespace(faces=[None])]
    mask = np.zeros((256,256),np.float32)
    mask[90:205,120:126] = 1
    mask[118:220,140:149] = 1
    m.processors = [
        SimpleNamespace(type='swap', Run=lambda a,b,img: img[0]),
        SimpleNamespace(type='mask', processorname='mask_xseg', Run=lambda a,b: mask),
        SimpleNamespace(type='enhance', Run=lambda a,b,img: (np.full((512,512,3),230,np.uint8),2))]
    for dx, dy in [(0,0),(-20,12),(30,-18)]:
        original = np.random.default_rng(1).integers(0,150,(256,256,3),dtype=np.uint8)
        target = SimpleNamespace(kps=arcface_dst*2 + [16+dx,dy])
        with patch('roop.globals.autorotate_faces',False):
            out = m.process_face(0,target,original.copy())
        y,x = np.where(mask)
        assert np.array_equal(out[y+dy,x+dx], original[y+dy,x+dx])
        assert (out[130+dy,133+dx]==230).all()

def test_auto_quality():
    from roop import auto_quality as aq
    from unittest.mock import patch
    from settings import Settings
    from tempfile import TemporaryDirectory
    from pathlib import Path
    face = SimpleNamespace(kps=np.float32([[0,0],[25,0]]))
    assert aq.choose_size(face) == 128
    face.kps[1,0] = 60
    assert aq.choose_size(face) == 256
    face.kps[1,0] = 120
    with patch('torch.cuda.is_available',return_value=True):
        with patch('torch.cuda.mem_get_info',return_value=(1024**3, 8*1024**3)):
            assert aq.choose_size(face) == 256
        with patch('torch.cuda.mem_get_info',return_value=(4*1024**3, 8*1024**3)):
            assert aq.choose_size(face) == 512
    points = [[128,220]]
    for x in (60,94,118,142,166):
        points.extend([[x,y] for y in (160,130,105,80)])
    mask = aq.hand_mask([np.float32(points)], np.eye(2,3),256)
    assert mask[105,94] == mask[105,118] == 1 and mask[105,106] < .1
    img = np.full((256,256,3),80,np.uint8)
    corrected,_,ratio = aq.balance(img,None,img+50,mask,.6,face)
    assert corrected.max()==90 and 0 < ratio < 1
    face.pose = [0,45,0]
    assert aq.balance(img,None,img,mask,.6,face)[2] < ratio
    with TemporaryDirectory() as d:
        p = Path(d)/'config.yaml'
        p.write_text('photo_preset_version: 1\nsubsample_upscale: 256px\n')
        cfg = Settings(p)
        assert cfg.subsample_upscale == 'Auto Quality'
        cfg.subsample_upscale = '256px'
        cfg.save()
        assert Settings(p).subsample_upscale == '256px'


if __name__ == '__main__':
    test_photo()
    test_occlusions()
    test_auto_quality()
    print('Photo, occlusion and Auto Quality checks passed')
