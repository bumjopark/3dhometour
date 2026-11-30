import importlib.util
from pathlib import Path
import unittest
import tempfile,subprocess
import numpy as np
import cv2

path=Path(__file__).resolve().parents[1]/'scripts/exterior_panorama.py'
spec=importlib.util.spec_from_file_location('exterior_panorama',path);pan=importlib.util.module_from_spec(spec);spec.loader.exec_module(pan)

class PanoramaTests(unittest.TestCase):
    def test_ambiguous_or_other_video_direction_is_not_invented(self):
        seg=[{'room':'living','video':'p','startSeconds':0,'endSeconds':5},{'room':'kitchen','video':'p','startSeconds':5,'endSeconds':10}]
        win=[{'room':'living','facade':'south'},{'room':'kitchen','facade':'north'}]
        self.assertEqual(pan.facade_for_time(3,'p',seg,win),('south',['living']))
        self.assertIsNone(pan.facade_for_time(5,'p',seg,win)[0])
        self.assertIsNone(pan.facade_for_time(3,'another-unit',seg,win)[0])

    def test_selection_spans_time_and_rooms_instead_of_only_sharpest_room(self):
        rows=[{'seconds':i,'rooms':['a' if i<50 else 'b'],'quality':100-i} for i in range(100)]
        chosen=pan.choose_frames(rows,12)
        self.assertEqual(len(chosen),12);self.assertEqual({r['rooms'][0] for r in chosen},{'a','b'})
        self.assertGreater(max(r['seconds'] for r in chosen),90)

    def test_direction_extension_follows_real_matches_but_stops_at_cut_or_conflict(self):
        rng=np.random.default_rng(9)
        a=cv2.GaussianBlur(rng.integers(0,256,(240,360,3),dtype=np.uint8),(3,3),0)
        cut=cv2.GaussianBlur(rng.integers(0,256,(240,360,3),dtype=np.uint8),(3,3),0)
        gate={'minimum_ransac_inliers':24,'median_inlier_error_px_max':3}
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);rows=[]
            for i,image in enumerate([a,np.roll(a,4,axis=1),cut,np.roll(cut,3,axis=1)]):
                cv2.imwrite(str(root/f'{i}.png'),image);cv2.imwrite(str(root/f'{i}-mask.png'),np.full(image.shape[:2],255,np.uint8))
                rows.append({'seconds':i,'facade':'south' if i==0 else None,'rooms':['living'] if i==0 else [],'frame':f'{i}.png','mask':f'{i}-mask.png'})
            result=pan.propagate_directions(rows,root,None,{},gate)
            self.assertEqual(result['assigned_seconds'],[1]);self.assertIsNone(rows[2]['facade']);self.assertIsNone(rows[3]['facade'])
            cv2.imwrite(str(root/'2.png'),np.roll(a,8,axis=1))
            rows[1].update(facade=None,rooms=[]);rows[2].update(facade='north',rooms=['kitchen'])
            result=pan.propagate_directions(rows,root,None,{},gate)
            self.assertIsNone(rows[1]['facade']);self.assertTrue(result['conflicting_components'])

    def test_unrelated_untextured_frames_do_not_become_a_panorama(self):
        im=np.zeros((160,240,3),np.uint8);mask=np.full((160,240),255,np.uint8)
        gate={'minimum_ransac_inliers':24,'median_inlier_error_px_max':3,'minimum_source_frames':2,'maximum_angular_span_degrees':180}
        with self.assertRaisesRegex(ValueError,'No component'):
            pan.cylindrical_median([im,im],[mask,mask],{},gate)

    def test_supported_shift_keeps_missing_pixels_transparent(self):
        rng=np.random.default_rng(7);base=rng.integers(0,256,(200,420,3),dtype=np.uint8);base=cv2.GaussianBlur(base,(3,3),0)
        first=base[:,:320];second=base[:,50:370]
        mask=np.full((200,320),255,np.uint8);mask[:25]=0;mask[-25:]=0
        mask[65:120,120:145]=0
        settings={'assumed_vertical_fov_degrees':70,'maximum_asset_dimension':512,'minimum_overlap_pixels':120,'photometric_gain_bounds':[.7,1.4],'mask_feather_fraction':.15}
        gate={'minimum_ransac_inliers':24,'median_inlier_error_px_max':3,'minimum_source_frames':2,'maximum_angular_span_degrees':180}
        rgba,coverage,fit=pan.cylindrical_median([first,second],[mask,mask],settings,gate)
        self.assertEqual(len(fit['selected_component']),2)
        self.assertTrue(np.all(rgba[:,:,3][coverage==0]==0))
        self.assertGreater(fit['repeated_observation_fraction'],.5)
        self.assertGreater(np.count_nonzero(rgba[:,:,3]>0),1000)

    def test_rotation_calibration_recovers_independently_constructed_camera(self):
        focal=650.;w=960;h=540;k=np.array([[focal,0,w/2],[0,focal,h/2],[0,0,1.]])
        edges=[]
        for vector in [[.03,.15,.01],[-.08,-.2,.02],[.12,.1,-.03]]:
            rotation=cv2.Rodrigues(np.array(vector,float))[0];matrix=k@rotation@np.linalg.inv(k);matrix/=matrix[2,2]
            edges.append({'matrix':matrix.tolist()})
        estimated,report=pan.calibrate_focal(edges,w,h)
        self.assertAlmostEqual(estimated,focal,places=2);self.assertFalse(report['at_bound'])

    def test_static_graphic_detection_fills_enclosed_overlay_not_only_letters(self):
        rng=np.random.default_rng(12);samples=[]
        for _ in range(12):
            image=rng.integers(30,220,(180,320,3),dtype=np.uint8);image=cv2.GaussianBlur(image,(13,13),0)
            cv2.rectangle(image,(8,7),(78,43),(220,220,220),-1)
            cv2.rectangle(image,(14,12),(71,37),(40,40,40),2);cv2.line(image,(20,13),(60,36),(20,20,20),2)
            samples.append(image)
        mask=pan.static_overlay(samples)
        self.assertGreater(mask[25,40],0);self.assertEqual(mask[100,170],0)

    def test_illustrative_palette_ignores_hidden_rgb_and_contains_no_fine_detail(self):
        rgba=np.zeros((120,180,4),np.uint8);rgba[:,:,:3]=[0,255,0]
        rgba[30:90,40:140]=[120,130,140,255]
        field=pan.illustrative_colour_field(rgba)
        self.assertEqual(field.shape,(64,96,3))
        self.assertLess(np.abs(field.astype(float)-[120,130,140]).max(),2)

    def test_real_av1_input_decodes_all_samples_and_original_resolution(self):
        import imageio_ffmpeg
        with tempfile.TemporaryDirectory() as directory:
            source=Path(directory)/'self-generated-red.av1.mp4'
            subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(),'-nostdin','-hide_banner','-loglevel','error','-f','lavfi','-i','color=c=red:s=64x48:r=5:d=1','-c:v','libaom-av1','-cpu-used','8','-threads','1','-crf','35',str(source)],check=True)
            reader=pan.VideoReader(source)
            try:
                frames=list(reader.scan(.2,32));native=reader.frame(.4)
                self.assertEqual(len(frames),5);self.assertEqual(frames[-1][1],.8)
                self.assertEqual(frames[0][2].shape,(24,32,3));self.assertEqual(native.shape,(48,64,3))
                self.assertGreater(float(native[:,:,2].mean()),220);self.assertLess(float(native[:,:,:2].mean()),20)
            finally:reader.close()

class NestedWindowTests(unittest.TestCase):
    def test_seam_blend_never_samples_redacted_pixels(self):
        rng=np.random.default_rng(5);image=rng.integers(70,180,(80,120,3),dtype=np.uint8)
        left=np.zeros((80,120),bool);left[:,:80]=True
        right=np.zeros_like(left);right[:,40:]=True
        redacted=(slice(25,50),slice(50,70));left[redacted]=False;right[redacted]=False
        a=image.copy();b=image.copy();a[~left]=[255,0,0];b[~right]=[255,0,0]
        blended,report=pan.graphcut_blend([a,b],[left,right],6,seam_max_side=64)
        self.assertEqual(int(blended[redacted].sum()),0)
        observed=left|right
        self.assertLess(float(np.abs(blended[observed].astype(float)-image[observed]).max()),2)
        self.assertFalse(report['depth_recovered'])
        self.assertEqual(report['seam_resolution'][0],64)
        self.assertEqual(report['output_resolution'],[120,80])

    def test_nested_window_requires_positive_outdoor_classification(self):
        detector=pan.Detector.__new__(pan.Detector)
        detector.window_ids=[1];detector.outdoor_ids=[2]
        detector.settings={'outdoor_probability_min':.5,'window_component_area_min':.003,'window_component_min_side':20,'window_crop_levels':1}
        def semantic(image):
            h,w=image.shape[:2];labels=np.zeros((h,w),dtype=np.int64)
            if h==100:labels[10:90,10:90]=1
            elif h==80:labels[20:60,20:60]=1
            elif h==40:labels[:]=2
            return labels,np.ones((h,w))
        detector.semantic=semantic;image=np.full((100,100,3),128,np.uint8)
        first,_,_=detector.exterior_mask(image);self.assertEqual(int((first>0).sum()),0)
        detector.settings['window_crop_levels']=2
        nested,_,_=detector.exterior_mask(image)
        self.assertGreater(int((nested>0).sum()),1000)
        self.assertEqual(int((nested[:30]>0).sum()),0)
        detector.outdoor_ids=[3]
        unknown,_,_=detector.exterior_mask(image);self.assertEqual(int((unknown>0).sum()),0)

if __name__=='__main__':unittest.main()
