use crate::install;
use std::borrow::Cow;
use std::collections::HashMap;
use std::io;
use tauri::utils::assets::{AssetKey, AssetsIter, CspHash};
use tauri::{Assets, Runtime};

/// The pages of the window, read from the payload in the EXE and never from the disk. They are not
/// compiled in, so that a build with changed pages needs no compiler.
pub struct Pages(HashMap<String, Vec<u8>>);

impl Pages {
    pub fn read() -> io::Result<Self> {
        let pages: HashMap<_, _> = install::files("source/tactics_ui")?.into_iter().collect();
        if !pages.contains_key("/index.html") {
            return Err(io::Error::other("This EXE was built without its pages"));
        }
        Ok(Self(pages))
    }
}

impl<R: Runtime> Assets<R> for Pages {
    fn get(&self, key: &AssetKey) -> Option<Cow<'_, [u8]>> {
        self.0
            .get(key.as_ref())
            .map(|page| Cow::Borrowed(page.as_slice()))
    }

    fn iter(&self) -> Box<AssetsIter<'_>> {
        Box::new(
            self.0
                .iter()
                .map(|(name, page)| (Cow::Borrowed(name.as_str()), Cow::Borrowed(page.as_slice()))),
        )
    }

    /// Hashes are only for inline scripts. The pages have none, and the policy refuses them.
    fn csp_hashes(&self, _: &AssetKey) -> Box<dyn Iterator<Item = CspHash<'_>> + '_> {
        Box::new(std::iter::empty())
    }
}
