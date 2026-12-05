class Lunaris < Formula
  desc "Native Lunaris control plane CLI and MCP server"
  homepage "https://lunaris.app/"
  url "https://github.com/LunarisApp/lunaris/releases/download/v0.0.9/" \
      "lunaris-cli-0.0.9-universal-apple-darwin.zip"
  sha256 "078d96e4246fac5eec5b2989716d6a0da7267dfb9a3ef09fef36f494fe49c4f5"
  license "MIT"

  depends_on macos: :ventura

  def install
    bin.install "lunaris"
    pkgshare.install "LICENSE", "THIRD-PARTY-LICENSES.txt"
  end

  test do
    assert_match version.to_s, shell_output("#{bin}/lunaris --version")
  end
end
