impl SessionStore {
    pub fn save_and_reset(&mut self) -> Result<(), BrowserError> {
        self.write(self.path())?;
        self.reset();
        Ok(())
    }
}
