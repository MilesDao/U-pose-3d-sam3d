import numpy as np
from scipy.spatial.transform import Rotation as R
from typing import List, Tuple, Dict

def kabsch_align(P: np.ndarray, Q: np.ndarray) -> np.ndarray:
    """
    Align Q to P using Kabsch algorithm (SVD).
    Args:
        P: Reference points (N, 3)
        Q: Test points (N, 3)
    Returns:
        Q_aligned: (N, 3)
    """
    # 1. Center the sets
    p_mean = np.mean(P, axis=0)
    q_mean = np.mean(Q, axis=0)
    
    P_c = P - p_mean
    Q_c = Q - q_mean
    
    # 2. Compute covariance matrix
    H = np.dot(Q_c.T, P_c)
    
    # 3. SVD
    U, S, Vt = np.linalg.svd(H)
    
    # 4. Optimal rotation
    V = Vt.T
    Rot = np.dot(V, U.T)
    
    # 5. Handle reflection
    if np.linalg.det(Rot) < 0:
        V[:, 2] *= -1
        Rot = np.dot(V, U.T)
        
    # 6. Transform Q
    Q_aligned = np.dot(Q_c, Rot.T) + p_mean
    return Q_aligned

def compute_bone_errors(P: np.ndarray, Q: np.ndarray, links: List[Tuple[int, int]]) -> List[float]:
    """
    Compute angular error (degrees) for each bone segment.
    """
    errors = []
    for l1, l2 in links:
        if l1 >= len(P) or l2 >= len(P) or l1 >= len(Q) or l2 >= len(Q):
            errors.append(0.0)
            continue
            
        v_p = P[l2] - P[l1]
        v_q = Q[l2] - Q[l1]
        
        norm_p = np.linalg.norm(v_p)
        norm_q = np.linalg.norm(v_q)
        
        if norm_p < 1e-6 or norm_q < 1e-6:
            errors.append(0.0)
            continue
            
        cos_theta = np.dot(v_p, v_q) / (norm_p * norm_q)
        angle = np.arccos(np.clip(cos_theta, -1.0, 1.0))
        errors.append(float(np.degrees(angle)))
    return errors

def preprocess_poses(ref_frames: List[np.ndarray], exam_frames: List[np.ndarray], links: List[Tuple[int, int]]) -> Dict:
    """
    Process all frames: align exam to ref and compute errors.
    """
    n_frames = min(len(ref_frames), len(exam_frames))
    aligned_exam = []
    errors = []
    
    for f in range(n_frames):
        P = ref_frames[f]
        Q = exam_frames[f]
        
        # Align
        Qa = kabsch_align(P, Q)
        aligned_exam.append(Qa)
        
        # Errors
        err = compute_bone_errors(P, Qa, links)
        errors.append(err)
        
    return {
        "ref": [f.tolist() for f in ref_frames[:n_frames]],
        "exam": [f.tolist() for f in aligned_exam],
        "exam_raw": [f.tolist() for f in exam_frames[:n_frames]],
        "errors": errors
    }
