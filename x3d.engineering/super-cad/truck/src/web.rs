//! What a web page calls. Plain numbers and one text buffer, so no binding generator is needed.
use crate::{Trouble, from_x3d, gears::Train, measure, part};
use std::{cell::RefCell, slice, str};

thread_local! { static OUT: RefCell<Vec<u8>> = const { RefCell::new(Vec::new()) }; }

fn say(r: Result<String, Trouble>) -> bool {
    let (ok, text) = match r { Ok(t) => (true, t), Err(e) => (false, e.0) };
    OUT.with(|o| *o.borrow_mut() = text.into_bytes());
    ok
}

/// Where the last answer is, and how long it is.
#[unsafe(no_mangle)]
pub extern "C" fn out_at() -> *const u8 { OUT.with(|o| o.borrow().as_ptr()) }
#[unsafe(no_mangle)]
pub extern "C" fn out_len() -> usize { OUT.with(|o| o.borrow().len()) }

/// Room for the page to put text in. Give the same length back to `drop_room`.
#[unsafe(no_mangle)]
pub extern "C" fn room(n: usize) -> *mut u8 { Box::leak(vec![0u8; n].into_boxed_slice()).as_mut_ptr() }

/// # Safety
/// `at` and `n` must come from [`room`].
#[unsafe(no_mangle)]
pub unsafe extern "C" fn drop_room(at: *mut u8, n: usize) { drop(unsafe { Box::from_raw(std::ptr::slice_from_raw_parts_mut(at, n)) }) }

pub const PARTS: [&str; 4] = ["sun", "planet", "ring", "carrier"];

/// Build one part of a gear train. `step` 0 answers with a `CADPart`, 1 with a STEP file.
#[unsafe(no_mangle)]
pub extern "C" fn train(which: usize, step: bool, module: f64, sun: usize, planet: usize, planets: usize, thin: f64, width: f64) -> bool {
    let t = Train { module, sun, planet, planets, thin, width };
    say((|| {
        let name = PARTS.get(which).ok_or_else(|| Trouble("no such part".into()))?;
        let (solid, volume) = t.part(name)?;
        if step { crate::to_step(&solid, name) } else { part(&solid.compress().boundaries, name, Some(volume)) }
    })())
}

/// Read exact X3D from [`room`] and answer with what the kernel measures at `tol`, as JSON.
///
/// # Safety
/// `at` and `n` must come from [`room`] and hold UTF-8.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn weigh(at: *const u8, n: usize, tol: f64) -> bool {
    let text = unsafe { slice::from_raw_parts(at, n) };
    say((|| {
        let text = str::from_utf8(text).map_err(|e| Trouble(e.to_string()))?;
        let rows: Vec<String> = from_x3d(text)?.iter().map(|(name, s)| {
            let m = measure(s, tol);
            format!("{{\"part\":\"{name}\",\"faces\":{},\"volume\":{},\"closed\":{},\"triangles\":{}}}", s.faces.len(), m.volume, m.closed, m.triangles)
        }).collect();
        Ok(format!("[{}]", rows.join(",")))
    })())
}
